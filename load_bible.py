"""Load STEPBible-Data TAHOT (Hebrew OT) and TAGNT (Greek NT) into Neon."""
import glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import neon
from load import insert

BASE = sys.argv[1]  # .../STEPBible-Data/Translators Amalgamated OT+NT

BOOKS = ('Gen Exo Lev Num Deu Jos Jdg Rut 1Sa 2Sa 1Ki 2Ki 1Ch 2Ch Ezr Neh Est Job Psa Pro Ecc Sng Isa Jer Lam Ezk Dan '
         'Hos Jol Amo Oba Jon Mic Nam Hab Zep Hag Zec Mal '
         'Mat Mrk Luk Jhn Act Rom 1Co 2Co Gal Eph Php Col 1Th 2Th 1Ti 2Ti Tit Phm Heb Jas 1Pe 2Pe 1Jn 2Jn 3Jn Jud Rev').split()
ORDER = {b: i + 1 for i, b in enumerate(BOOKS)}
REF = re.compile(r'^([1-3]?[A-Z][a-z]+)\.(\d+)\.(\d+)(?:[\(\[]([^\)\]]+)[\)\]])?#(\d+)=(.*)$')

SCHEMA = """
create table if not exists bible_books (
  book text primary key, book_order int not null unique, testament text not null
);
create table if not exists bible_words (
  id bigserial primary key,
  testament text not null,             -- OT (TAHOT Hebrew) / NT (TAGNT Greek)
  book text not null,
  chapter int not null,
  verse int not null,                  -- English (KJV-style) versification
  alt_ref text,                        -- Hebrew or Greek-edition versification when it differs, e.g. 32.1
  word_num int not null,
  word_type text,                      -- OT: L=Leningrad, Q(K)=Qere... NT: N=NA27/28, K=KJV/TR, O=other; lower case = minor
  in_main_text boolean not null,       -- OT: Leningrad/Qere reading; NT: in NA27/28
  original text,                       -- Hebrew (with / between morphemes) or Greek
  translit text,
  translation text,                    -- English gloss for this word
  strongs text,                        -- dStrongs as given (OT: prefixes/{main}/suffixes; NT: main)
  main_strong text,                    -- the key lexical dStrong, joins to lexicon.strong_detail
  grammar text,
  meaning_variants text,
  spelling_variants text,
  strong_instance text,                -- OT 'Root dStrong+Instance' / NT 'sStrong+Instance'
  alt_strongs text,
  conjoin text,
  expanded_strongs text,               -- OT only
  dictionary_gloss text,               -- NT only: dictionary form = gloss
  editions text,                       -- NT only: which Greek editions contain the word
  spanish text,                        -- NT only
  sub_meaning text                     -- NT only
);
create index if not exists bible_words_ref_idx on bible_words (book, chapter, verse, word_num);
create index if not exists bible_words_strong_idx on bible_words (main_strong);
create table if not exists bible_verses (
  book text not null,
  chapter int not null,
  verse int not null,
  testament text not null,
  book_order int not null,
  original_text text,                  -- main text (Leningrad+Qere / NA27-28)
  english_gloss text,                  -- word-by-word gloss in original word order
  word_count int not null,
  primary key (book, chapter, verse),
  search tsvector generated always as (to_tsvector('english', coalesce(english_gloss, ''))) stored
);
create index if not exists bible_verses_order_idx on bible_verses (book_order, chapter, verse);
create index if not exists bible_verses_search_idx on bible_verses using gin (search);
"""


def nz(v):
    v = (v or '').strip()
    return v or None


def main_strong(s, testament):
    if not s: return None
    if testament == 'OT':
        m = re.search(r'\{([^}]+)\}', s)
        s = m.group(1) if m else s.split('/')[0]
    return re.split(r'[=\\/|«]', s)[-1 if '«' in s and testament == 'NT' else 0].strip() or None


def parse(testament, files):
    words = []
    for f in sorted(files):
        for line in open(f, encoding='utf-8-sig'):
            line = line.rstrip('\n\r')
            m = REF.match(line.split('\t', 1)[0])
            if not m: continue
            book, ch, vs, alt, wn, wtype = m.groups()
            c = line.split('\t') + [''] * 17
            if testament == 'OT':
                orig, translit = c[1], c[2]
                w = dict(translation=nz(c[3]), strongs=nz(c[4]), grammar=nz(c[5]), meaning_variants=nz(c[6]),
                         spelling_variants=nz(c[7]), strong_instance=nz(c[8]), alt_strongs=nz(c[9]), conjoin=nz(c[10]),
                         expanded_strongs=nz(c[11]), dictionary_gloss=None, editions=None, spanish=None, sub_meaning=None)
                main = wtype[:1] in ('L', 'Q')
                strongs = c[4]
            else:
                gm = re.match(r'^(.*?)\s*\(([^)]*)\)\s*$', c[1])
                orig, translit = (gm.group(1), gm.group(2)) if gm else (c[1], '')
                sg = c[3].split('=', 1)
                strongs = sg[0]
                w = dict(translation=nz(c[2]), strongs=nz(sg[0]), grammar=nz(sg[1]) if len(sg) > 1 else None,
                         dictionary_gloss=nz(c[4]), editions=nz(c[5]), meaning_variants=nz(c[6]), spelling_variants=nz(c[7]),
                         spanish=nz(c[8]), sub_meaning=nz(c[9]), conjoin=nz(c[10]), strong_instance=nz(c[11]),
                         alt_strongs=nz(c[12]), expanded_strongs=None)
                main = wtype[:1] in ('N', 'n')
            words.append(dict(testament=testament, book=book, chapter=int(ch), verse=int(vs), alt_ref=nz(alt),
                              word_num=int(wn), word_type=nz(wtype), in_main_text=main, original=nz(orig),
                              translit=nz(translit), main_strong=main_strong(strongs, testament), **w))
    return words


def verses(words):
    out, cur = [], None
    for w in words:
        key = (w['book'], w['chapter'], w['verse'])
        if cur is None or cur['key'] != key:
            cur = dict(key=key, testament=w['testament'], orig=[], eng=[], n=0)
            out.append(cur)
        if not w['in_main_text']: continue
        cur['n'] += 1
        o = (w['original'] or '').replace('\\', '')
        if w['testament'] == 'OT': o = o.replace('/', '')
        if o: cur['orig'].append(o)
        e = (w['translation'] or '').replace('/ ', ' ').replace('/', ' ')
        if e: cur['eng'].append(e)
    rows = []
    for v in out:
        b, c, n = v['key']
        rows.append(dict(book=b, chapter=c, verse=n, testament=v['testament'], book_order=ORDER[b],
                         original_text=' '.join(v['orig']).replace('־ ', '־') or None, english_gloss=' '.join(v['eng']) or None,
                         word_count=v['n']))
    return rows


if __name__ == '__main__':
    ot = parse('OT', glob.glob(os.path.join(BASE, 'TAHOT *.txt')))
    nt = parse('NT', glob.glob(os.path.join(BASE, 'TAGNT *.txt')))
    unknown = {w['book'] for w in ot + nt} - set(ORDER)
    assert not unknown, unknown
    ot.sort(key=lambda w: (ORDER[w['book']], w['chapter'], w['verse'], w['word_num']))
    nt.sort(key=lambda w: (ORDER[w['book']], w['chapter'], w['verse'], w['word_num']))
    print('parsed', len(ot), 'OT words,', len(nt), 'NT words', flush=True)
    if '--dry' in sys.argv:
        for w in ot[:2] + nt[:2]: print(w)
        for v in verses(ot[:20] + nt[:30])[:3]: print(v)
        sys.exit()
    sql = re.sub(r'--[^\n]*', '', SCHEMA)
    for s in [s.strip() for s in sql.split(';') if s.strip()]:
        neon.query(s)
    insert('bible_books', [dict(book=b, book_order=i, testament='OT' if i <= 39 else 'NT') for b, i in ORDER.items()])
    insert('bible_words', ot + nt, 3_000_000)
    insert('bible_verses', verses(ot) + verses(nt))
    neon.query("insert into data_sources values ('bible_words', 'STEPBible-Data: TAHOT (4 files), TAGNT (2 files)', "
               "'Word-by-word tagged Hebrew OT and Greek NT, with bible_verses and bible_books built from them', 'STEPBible.org, CC BY 4.0') "
               "on conflict (name) do nothing")
