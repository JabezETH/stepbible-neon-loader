"""Load the rest of STEPBible-Data: brief + LSJ lexicons, morphology codes, proper names (TIPNR),
versification (TVTMS), ESV tags (TTESV) and the tagged Arabic SVD Bible."""
import glob, html, json, os, re, sys, zipfile
sys.path.insert(0, os.path.dirname(__file__))
import neon
from load import insert

R = sys.argv[1]  # STEPBible-Data root
G = lambda pat: sorted(glob.glob(os.path.join(R, pat)))
nz = lambda v: (v or '').strip() or None

from load_bible import BOOKS
OSIS = ('Gen Exod Lev Num Deut Josh Judg Ruth 1Sam 2Sam 1Kgs 2Kgs 1Chr 2Chr Ezra Neh Esth Job Ps Prov Eccl Song Isa Jer Lam Ezek Dan '
        'Hos Joel Amos Obad Jonah Mic Nah Hab Zeph Hag Zech Mal Matt Mark Luke John Acts Rom 1Cor 2Cor Gal Eph Phil Col 1Thess 2Thess '
        '1Tim 2Tim Titus Phlm Heb Jas 1Pet 2Pet 1John 2John 3John Jude Rev').split()
OSIS2STEP = dict(zip(OSIS, BOOKS))
ESV2STEP = {'Ezek': 'Ezk', 'Joel': 'Jol', 'Nah': 'Nam', 'Song': 'Sng'}

SCHEMA = """
create table if not exists stepbible_lexicons (
  id serial primary key,
  source text not null,          -- TBESG (brief Greek), TBESH (brief Hebrew), TFLSJ (full LSJ Greek)
  estrong text, dstrong text, ustrong text,
  lemma text, translit text, morph text, gloss text,
  definition text
);
create index if not exists stepbible_lexicons_dstrong_idx on stepbible_lexicons (dstrong);
create index if not exists stepbible_lexicons_ustrong_idx on stepbible_lexicons (ustrong);

create table if not exists morphology_codes (
  language text not null,        -- greek / hebrew
  code text not null,
  parsing text,                  -- e.g. Function=Adjective; Case=Accusative; ...
  parsing_fields jsonb,
  english text,                  -- the parsing as an English phrase
  meaning text,
  example text,
  primary key (language, code)
);
create table if not exists morphology_brief_codes (
  id serial primary key,
  language text not null,
  code text not null,
  example text,
  meaning text
);

create table if not exists proper_names (
  unique_name text primary key,  -- e.g. Aaron@Exo.4.14-Heb
  ustrong text,
  category text not null,        -- PERSON(s), PLACE, OTHER, PLACE+PERSON, EXCLUDED OTHER
  description text,              -- people/other: description; places: OpenBible name
  details jsonb,                 -- the other header fields, named for this category
  summary text,
  type text,
  all_names text, fewest_names text, all_dstrongs text, all_refs text, ref_count int,
  briefest text, brief text, short text, article text, ambiguity text
);
create table if not exists proper_name_forms (
  id serial primary key,
  unique_name text not null,     -- parent proper_names.unique_name
  significance text,             -- Named, Spelled, Aramaic, Greek, ...
  form_name text,
  dstrong text,                  -- dStrong«eStrong=Hebrew/Greek
  translated text,
  first_refs text,
  all_refs text
);
create index if not exists proper_name_forms_parent_idx on proper_name_forms (unique_name);

create table if not exists versification_mappings (
  id serial primary key,
  source_type text, source_ref text, standard_ref text, action text,
  note_marker text, reversification_note text, versification_note text,
  ancient_versions text, tests text
);
create index if not exists versification_mappings_src_idx on versification_mappings (source_ref);
create index if not exists versification_mappings_std_idx on versification_mappings (standard_ref);

create table if not exists esv_tags (
  book text not null, chapter int not null, verse int not null,
  tags jsonb not null,           -- [{"words": "04+05", "strongs": "<08414>"}] : ESV word positions -> Strong's
  primary key (book, chapter, verse)
);

create table if not exists arabic_verses (
  book text not null, chapter int not null, verse int not null,
  text text,                     -- plain Arabic text (Smith & Van Dyck)
  osis text,                     -- original OSIS markup with Strong's tags
  primary key (book, chapter, verse)
);
create table if not exists arabic_words (
  id serial primary key,
  book text not null, chapter int not null, verse int not null,
  word_num text,                 -- Arabic word number(s), e.g. #01 - #02
  arabic text, strongs text, source_word text, lexicon_form text, gloss text,
  translit text, grammar text, source_word_num text
);
create index if not exists arabic_words_ref_idx on arabic_words (book, chapter, verse);
"""


def lexicons():
    rows = []
    for src, pat in (('TBESG', 'Lexicons/TBESG*.txt'), ('TBESH', 'Lexicons/TBESH*.txt'), ('TFLSJ', 'Lexicons/TFLSJ*.txt')):
        for f in G(pat):
            for line in open(f, encoding='utf-8-sig'):
                c = line.rstrip('\r\n').split('\t')
                if len(c) < 8 or not re.match(r'^[GH]\d', c[0]): continue
                rows.append(dict(source=src, estrong=nz(c[0]), dstrong=nz(c[1].split('=')[0]), ustrong=nz(c[2]),
                                 lemma=nz(c[3]), translit=nz(c[4]), morph=nz(c[5]), gloss=nz(c[6]), definition=nz(c[7])))
    insert('stepbible_lexicons', rows, 2_000_000)


def morphology():
    codes, brief = [], []
    for lang, pat in (('greek', 'Morphology codes/TEGMC*.txt'), ('hebrew', 'Morphology codes/TEHMC*.txt')):
        lines = open(G(pat)[0], encoding='utf-8-sig').read().split('\n')
        section, cur = None, None
        for line in lines:
            line = line.rstrip('\r')
            if line.startswith('BRIEF LEXICAL'): section = 'brief'; continue
            if line.startswith('FULL MORPHOLOGY'): section = 'full'; continue
            c = [x.strip() for x in line.split('\t')]
            if section == 'full' or (cur is not None):
                if line.strip() == '$' or line.strip() == '':
                    cur = None if line.strip() == '$' else cur
                    continue
                if not line.startswith('\t') and len(c) >= 2 and '=' in c[1] and ('Function=' in c[1] or ';' in c[1]):
                    parsing = c[1].strip()
                    fields = {k.strip(): v.strip() for k, v in (p.split('=', 1) for p in parsing.split(';') if '=' in p)}
                    cur = dict(language=lang, code=c[0], parsing=parsing, parsing_fields=fields, english=None, meaning=None, example=None)
                    codes.append(cur)
                    continue
                if cur is not None and line.startswith('\t'):
                    t = line.strip().strip('"').strip()
                    for k in ('english', 'meaning', 'example'):
                        if cur[k] is None: cur[k] = t or None; break
                    continue
            if section == 'brief' and len(c) >= 2 and c[0] and c[0] != 'Code' and not c[0].startswith(('*', '=', '(')) \
                    and len(c[0]) < 40 and any(x for x in c[1:3]):
                brief.append(dict(language=lang, code=c[0], example=nz(c[1]), meaning=nz(c[2]) if len(c) > 2 else None))
    seen, uniq = set(), []
    for r in codes:
        k = (r['language'], r['code'])
        if k not in seen: seen.add(k); uniq.append(r)
    insert('morphology_codes', uniq)
    insert('morphology_brief_codes', brief)


DETAIL_KEYS = {
    'PERSON': ['description', 'parents', 'siblings', 'partners', 'offspring', 'tribe_or_nation'],
    'PLACE': ['openbible_name', 'founder_or_origin', 'people_living_there', 'google_map_url', 'palopenmaps_url', 'geographical_area'],
    'OTHER': ['description', 'col3', 'col4', 'col5', 'col6', 'col7'],
}


def proper_names():
    text = open(G('Proper Nouns/TIPNR*.txt')[0], encoding='utf-8-sig').read()
    names, forms, seen = [], [], set()
    for chunk in re.split(r'(?m)^\$=+', text)[1:]:
        lines = [l.rstrip('\r') for l in chunk.split('\n')]
        category = lines[0].strip().split('\t')[0].strip()
        if len(lines) < 2: continue
        main = lines[1].split('\t')
        if '@' not in main[0] or '=' not in main[0]: continue  # the field-description header blocks
        uname, _, ustrong = main[0].partition('=')
        main += [''] * 10
        key = 'PLACE' if category.startswith('PLACE') and '+' not in category else ('PERSON' if 'PERSON' in category else 'OTHER')
        details = {k: v.strip() for k, v in zip(DETAIL_KEYS[key], main[1:7]) if v.strip() and v.strip() != '>'}
        rec = dict(unique_name=uname.strip(), ustrong=nz(ustrong), category=category,
                   description=nz(main[1]), details=details, summary=nz(main[7].lstrip('#')), type=nz(main[8]),
                   all_names=None, fewest_names=None, all_dstrongs=None, all_refs=None, ref_count=None,
                   briefest=None, brief=None, short=None, article=None, ambiguity=None)
        for l in lines[2:]:
            c = l.split('\t') + [''] * 8
            if l.startswith('– Total') or l.startswith('- Total'):
                rec.update(all_names=nz(c[1]), fewest_names=nz(c[2]), all_dstrongs=nz(c[3]), all_refs=nz(c[4]),
                           ref_count=int(c[5]) if c[5].strip().isdigit() else None)
            elif l.startswith(('– ', '- ')) and len(l.split('\t')) > 2:
                forms.append(dict(unique_name=rec['unique_name'], significance=nz(c[0].lstrip('–- ')), form_name=nz(c[1]),
                                  dstrong=nz(c[2]), translated=nz(c[3]), first_refs=nz(c[4]), all_refs=nz(c[5])))
            else:
                m = re.match(r'^@(Briefest|Brief|Short|Article|Ambiguity)=\s?(.*)$', l)
                if m: rec[m.group(1).lower()] = nz(m.group(2).split('\t')[0] if m.group(1) != 'Article' else m.group(2).rstrip('\t'))
        if rec['unique_name'] in seen: continue
        seen.add(rec['unique_name'])
        names.append(rec)
    insert('proper_names', names, 2_000_000)
    insert('proper_name_forms', forms)


def versification():
    lines = open(G('Versification/TVTMS*.txt')[0], encoding='utf-8-sig').read().split('\n')
    s = next(i for i, l in enumerate(lines) if l.startswith('#DataStart(Expanded)'))
    e = next(i for i, l in enumerate(lines) if l.startswith('#DataEnd(Expanded)'))
    rows = []
    for l in lines[s + 1:e]:
        c = l.rstrip('\r').split('\t') + [''] * 10
        if not c[0].strip() or c[0].startswith(('#', "'", 'SourceType')) or not c[1].strip(): continue
        rows.append(dict(source_type=nz(c[0]), source_ref=nz(c[1]), standard_ref=nz(c[2]), action=nz(c[3]),
                         note_marker=nz(c[4]), reversification_note=nz(c[5]), versification_note=nz(c[6]),
                         ancient_versions=nz(c[7]), tests=nz(c[8])))
    insert('versification_mappings', rows)


def esv():
    rows = {}
    for l in open(G('Tagged-Bibles/TTESV*.txt')[0], encoding='utf-8-sig'):
        m = re.match(r'^\$([1-3]?[A-Z][a-z]+) (\d+):(\d+)\t?(.*)$', l.rstrip('\r\n'))
        if not m: continue
        tags = []
        for t in m.group(4).split('\t'):
            if '=' in t:
                w, s = t.split('=', 1)
                tags.append({'words': w.strip(), 'strongs': s.strip()})
        rows[(ESV2STEP.get(m.group(1), m.group(1)), int(m.group(2)), int(m.group(3)))] = tags
    insert('esv_tags', [dict(book=b, chapter=c, verse=v, tags=t) for (b, c, v), t in rows.items()])


def arabic():
    xml = open(G('Tagged-Bibles/Arabic Bibles/AraSVD_sb-7.0.1*.xml')[0], encoding='utf-8').read()
    rows = []
    for m in re.finditer(r"<verse osisID='([^.']+)\.(\d+)\.(\d+)'>(.*?)</verse>", xml, re.S):
        body = m.group(4)
        plain = html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', body))).strip()
        rows.append(dict(book=OSIS2STEP[m.group(1)], chapter=int(m.group(2)), verse=int(m.group(3)), text=plain, osis=body))
    insert('arabic_verses', rows)
    words = []
    sources = [open(G('Tagged-Bibles/Arabic Bibles/TTAraSVD*NT*.txt')[0], encoding='utf-8-sig').read()]
    z = zipfile.ZipFile(G('Tagged-Bibles/Arabic Bibles/TTAraSVD*OT*.zip')[0])
    sources.insert(0, z.read(z.namelist()[0]).decode('utf-8-sig'))
    for text in sources:
        ref = None
        for l in text.split('\n'):
            l = l.rstrip('\r')
            m = re.match(r'^([1-3]?[A-Z][a-z]+)\.(\d+)\.(\d+)\s*$', l)
            if m: ref = (m.group(1), int(m.group(2)), int(m.group(3))); continue
            c = l.split('\t')
            if ref and len(c) >= 9 and c[0].startswith('#'):
                words.append(dict(book=ref[0], chapter=ref[1], verse=ref[2], word_num=nz(c[0]), arabic=nz(c[1]), strongs=nz(c[2]),
                                  source_word=nz(c[3]), lexicon_form=nz(c[4]), gloss=nz(c[5]), translit=nz(c[6]),
                                  grammar=nz(c[7]), source_word_num=nz(c[8])))
    insert('arabic_words', words)


SOURCES = [
    ('stepbible_lexicons', 'STEPBible-Data Lexicons: TBESG, TBESH, TFLSJ', 'Brief Greek/Hebrew lexicons and the full LSJ Greek lexicon', 'STEPBible.org, CC BY 4.0'),
    ('morphology_codes', 'STEPBible-Data Morphology codes: TEGMC, TEHMC', 'Greek and Hebrew morphology codes expanded (morphology_brief_codes holds the lexicon codes)', 'STEPBible.org, CC BY 4.0'),
    ('proper_names', 'STEPBible-Data Proper Nouns: TIPNR', 'Every person, place and other proper name with all references (forms in proper_name_forms)', 'STEPBible.org, CC BY 4.0'),
    ('versification_mappings', 'STEPBible-Data Versification: TVTMS (expanded data)', 'Verse-number mappings between English, Hebrew, Latin, Greek and other traditions', 'STEPBible.org, CC BY 4.0'),
    ('esv_tags', 'STEPBible-Data Tagged-Bibles: TTESV', "ESV word positions tagged with Strong's numbers (no ESV text)", 'Tyndale House / STEPBible.org, CC BY-NC (non-commercial)'),
    ('arabic_verses', 'STEPBible-Data Tagged-Bibles: AraSVD 7.0.1 OSIS, TTAraSVD', 'Smith & Van Dyck Arabic Bible text, plus arabic_words word-level tags', 'Arabic Bible Outreach Ministry / STEPBible.org, CC BY-SA 4.0'),
]

if __name__ == '__main__':
    steps = sys.argv[2:] or ['schema', 'lexicons', 'morphology', 'proper_names', 'versification', 'esv', 'arabic', 'sources']
    for s in steps:
        if s == 'schema':
            for st in [x.strip() for x in re.sub(r'--[^\n]*', '', SCHEMA).split(';') if x.strip()]:
                neon.query(st)
        elif s == 'sources':
            for a, b, c, d in SOURCES:
                neon.query('insert into data_sources values ($1,$2,$3,$4) on conflict (name) do update set source_file=excluded.source_file, '
                           'description=excluded.description, licence=excluded.licence', [a, b, c, d])
            print('data_sources updated')
        else:
            globals()[s]()
