import csv, io, json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import neon

D = sys.argv[1]  # .../step/core/data/create
csv.field_size_limit(10**9)


def read(p):
    return open(os.path.join(D, p), encoding='utf-8-sig').read()


def records(text, sep=re.compile(r'^(=|\$=)'), field=re.compile(r'^@([A-Za-z0-9_]+)[=:]\t?(.*)$')):
    """Parse STEP's '@Field=\\tvalue' record files. Lines not starting a field continue the previous one."""
    recs, cur, last = [], {}, None
    for line in text.split('\n'):
        line = line.rstrip('\r')
        if sep.match(line):
            if cur: recs.append(cur)
            cur, last = {}, None
            continue
        m = field.match(line)
        if m:
            k, v = m.group(1), m.group(2)
            cur[k] = (cur[k] + '\n' + v) if k in cur else v
            last = k
        elif last is not None:
            cur[last] += '\n' + line
    if cur: recs.append(cur)
    for r in recs:
        for k in r: r[k] = r[k].strip()
    return recs


def nz(v):
    return v if v not in (None, '') else None


def insert(table, rows, batch_bytes=3_000_000):
    if not rows: return
    cols = list(rows[0].keys())
    sql = f'insert into {table} ({",".join(cols)}) select {",".join(cols)} from jsonb_populate_recordset(null::{table}, $1::jsonb)'
    neon.query(f'truncate table {table} restart identity')
    batch, size, n = [], 0, 0
    def flush():
        nonlocal batch, size, n
        if batch:
            neon.query(sql, [json.dumps(batch, ensure_ascii=False)])
            n += len(batch); batch, size = [], 0
    for r in rows:
        s = len(json.dumps(r, ensure_ascii=False).encode())
        if size + s > batch_bytes: flush()
        batch.append(r); size += s
    flush()
    print(f'{table}: {n} rows', flush=True)


def lexicon():
    rows = []
    for lang, f, defkey in (('greek', 'lexicon/lexicon_greek.txt', 'MounceMedDef'), ('hebrew', 'lexicon/lexicon_hebrew.txt', 'BdbMedDef')):
        for r in records(read(f)):
            if 'dStrNo' not in r: continue
            freq = r.get('StrFreq', '')
            rows.append(dict(
                strong_detail=r['dStrNo'], strong=r.get('StrNo') or r['dStrNo'], language=lang,
                lemma=nz(r.get('STEPUnicodeAccented')), translit=nz(r.get('STEPTranslit')), gloss=nz(r.get('StepGloss')),
                word_type=nz(r.get('STEP_Type')), frequency=int(freq) if freq.isdigit() else None,
                short_def=nz(r.get('ShortDef')), brief_def=nz(r.get('BriefDef')), definition=nz(r.get(defkey)),
                lexical_group=nz(r.get('STEP_LexicalGroup')), related_numbers=nz(r.get('StepRelatedNos2')),
                fields=r))
    seen = {}
    for r in rows:
        if r['strong_detail'] in seen: print('duplicate', r['strong_detail'])
        seen[r['strong_detail']] = 1
    insert('lexicon', rows, 2_000_000)
    forms = []
    for line in read('lexicon/specific_forms.txt').splitlines():
        if ',' in line:
            s, form = line.split(',', 1)
            forms.append(dict(strong=s.strip(), form=form.strip()))
    insert('lexicon_specific_forms', forms)


def augmented():
    rows = [dict(augmented_strong=r['AugmentedStrong'], refs=nz(r.get('References')), lxx_refs=nz(r.get('LXXRefs')))
            for r in records(read('augmentedStrongs/augmented_strongs.txt')) if 'AugmentedStrong' in r]
    insert('augmented_strongs', rows)


def alternatives():
    rows = []
    for r in records(read('alternativeTranslations/alternativeTranslations.txt')):
        if 'Reference' not in r: continue
        opts = []
        for n in range(0, 10):
            if any(f'Options{x}{n}' in r for x in ('Type', 'Alternative', 'Qualifier')):
                opts.append(dict(n=n, type=nz(r.get(f'OptionsType{n}')), alternative=nz(r.get(f'OptionsAlternative{n}')),
                                 qualifier=nz(r.get(f'OptionsQualifier{n}'))))
        rows.append(dict(reference=r['Reference'], full_text=nz(r.get('FullText')), matching_text=nz(r.get('MatchingText')),
                         options=opts, fields=r))
    insert('alternative_translations', rows)


def nave():
    rows = [dict(entry_root=r['EntryRoot'], header=nz(r.get('FullHeader')), refs=nz(r.get('References')),
                 see_alternate=nz(r.get('SeeAlternate')))
            for r in records(read('nave/nave.txt')) if 'EntryRoot' in r]
    insert('nave_topics', rows)


def easton():
    # Easton entries start with @Headword (no separator line), so split on it explicitly.
    text = read('dictionary/easton.txt')
    chunks = re.split(r'(?m)^(?=@Headword:)', text)
    rows = []
    for ch in chunks:
        r = records(ch, sep=re.compile(r'^\0'), field=re.compile(r'^@([A-Za-z0-9_]+):\s?(.*)$'))
        if r and 'Headword' in r[0]:
            r = r[0]
            rows.append({'headword': r['Headword'], 'source': nz(r.get('Source')), 'class': nz(r.get('Class')),
                         'status': nz(r.get('Status')), 'body': nz(r.get('Text')), 'all_refs': nz(r.get('AllRefs'))})
    insert('dictionary_entries', rows)


def morphology():
    lines = [l for l in read('morphology/robinson_morphology.csv').splitlines() if not l.startswith('#')]
    rd = csv.reader(io.StringIO('\n'.join(lines)))
    header = next(rd)
    keys, seen = [], {}
    for h in header:
        h = h.strip() or 'col'
        seen[h] = seen.get(h, 0) + 1
        keys.append(h if seen[h] == 1 else f'{h} ({seen[h]})')
    rows = []
    for row in rd:
        if not row or not row[0].strip() or sum(1 for c in row if c.strip()) < 3: continue
        f = {k: v for k, v in zip(keys, row) if v != ''}
        g = lambda i: nz(row[i].strip()) if i < len(row) else None
        rows.append(dict(code=row[0].strip(), function=g(2), tense=g(3), voice=g(4), mood=g(5), person=g(6),
                         grammatical_case=g(7), number=g(8), gender=g(9), extra=g(10), fields=f))
    insert('morphology_robinson', rows)


def tips():
    rows = []
    for line in read('translationTips/TIPs_verse_list.csv').splitlines():
        if ', http' in line:
            ref, url = line.rsplit(', http', 1)
            rows.append(dict(reference=ref.strip(), url='http' + url.strip()))
    insert('translation_tips', rows)


def places():
    rows = []
    rd = csv.reader(io.StringIO(read('geography/openbible.tab')), delimiter='\t')
    next(rd)
    num = lambda s: float(re.sub(r'[^0-9.\-]', '', s)) if re.search(r'\d', s or '') else None
    for row in rd:
        if not row or not row[0].strip(): continue
        row += [''] * (6 - len(row))
        lat, lon = row[2].strip(), row[3].strip()
        try: la, lo = num(lat), num(lon)
        except ValueError: la = lo = None
        rows.append(dict(name=row[0].strip(), root=nz(row[1].strip()), lat_raw=nz(lat), lon_raw=nz(lon), lat=la, lon=lo,
                         verses=nz(row[4].strip()), comment=nz(row[5].strip())))
    insert('places', rows)


def genealogy():
    rd = csv.DictReader(io.StringIO(read('genealogy/basic.csv')))
    rows = [{k: nz((r.get(k) or '').strip()) for k in ('unique_key', 'person', 'father_key', 'mother_key', 'reference')} for r in rd]
    insert('genealogy', rows)


def timeline():
    enabled = {}
    for l in read('timeline/index.txt').splitlines():
        l = l.strip()
        if l: enabled[l.lstrip('-')] = not l.startswith('--')
    rows = []
    for f in sorted(os.listdir(os.path.join(D, 'timeline'))):
        if not f.endswith('.csv'): continue
        for r in csv.DictReader(io.StringIO(read('timeline/' + f))):
            g = lambda k: nz((r.get(k) or '').strip())
            if not g('ID') and not g('Name'): continue
            rows.append(dict(id=g('ID'), name=g('Name'), from_date=g('From'), to_date=g('To'), from2=g('From2'), to2=g('To2'),
                             importance=g('Importance'), certainty=g('Certainty'), flags=g('Flags'), timeline=g('Timeline'),
                             event_type=g('Type'), description=g('Description'), refs=g('Refs'),
                             notes=g('Notes') or g('Source'), source_file=f, enabled_in_step=enabled.get(f, False)))
    insert('timeline_events', rows)
    rd = csv.DictReader(io.StringIO(read('hotspot/hotspots.csv')))
    insert('timeline_hotspots', [dict(start_time=r['startTime'], end_time=r['endTime'], scale=r['scale'],
                                      magnify=float(r['magnify']), description=r['description'], color=r['color']) for r in rd])


def versions():
    rd = csv.DictReader(io.StringIO(read('versions/versions.csv')))
    insert('bible_versions_info', [dict(version=r['version'].strip(), info=nz(r['info'])) for r in rd])
    insert('version_documents', [dict(name=f[:-4], html=read('versions/' + f)) for f in ('ESV.txt', 'ESV_mini.txt')])


def sources():
    S = [
        ('lexicon', 'lexicon/lexicon_greek.txt, lexicon/lexicon_hebrew.txt', 'STEPBible extended Greek & Hebrew lexicons (disambiguated Strong\'s)', 'STEPBible / Tyndale House, CC BY 4.0'),
        ('lexicon_specific_forms', 'lexicon/specific_forms.txt', 'Word forms mapped to Strong\'s numbers', 'STEPBible, CC BY 4.0'),
        ('augmented_strongs', 'augmentedStrongs/augmented_strongs.txt', 'Augmented Strong\'s numbers and the verses using them', 'STEPBible, CC BY 4.0'),
        ('alternative_translations', 'alternativeTranslations/alternativeTranslations.txt', 'Alternative renderings of phrases', 'STEPBible'),
        ('nave_topics', 'nave/nave.txt', "Nave's Topical Bible", 'Public domain'),
        ('dictionary_entries', 'dictionary/easton.txt', "Easton's Bible Dictionary (sample entries only)", 'Public domain'),
        ('morphology_robinson', 'morphology/robinson_morphology.csv', 'Robinson Greek morphology codes explained', 'STEPBible'),
        ('translation_tips', 'translationTips/TIPs_verse_list.csv', 'Links to translation tips per verse', 'tips.translation.bible'),
        ('places', 'geography/openbible.tab', 'Bible places with coordinates', 'OpenBible.info, CC BY'),
        ('genealogy', 'genealogy/basic.csv', 'Basic genealogy (sample)', 'STEPBible'),
        ('timeline_events', 'timeline/*.csv', 'Biblical and historical timelines', 'Copyright Tyndale House, Cambridge'),
        ('timeline_hotspots', 'hotspot/hotspots.csv', 'Timeline zoom hotspots', 'Copyright Tyndale House, Cambridge'),
        ('bible_versions_info', 'versions/versions.csv', 'Notes on tagged Bible versions', 'STEPBible'),
        ('version_documents', 'versions/ESV.txt, versions/ESV_mini.txt', 'ESV preface', 'Crossway, copyright'),
    ]
    insert('data_sources', [dict(name=a, source_file=b, description=c, licence=d) for a, b, c, d in S])


if __name__ == '__main__':
    steps = sys.argv[2:] or ['sources', 'augmented', 'alternatives', 'nave', 'easton', 'morphology', 'tips', 'places',
                             'genealogy', 'timeline', 'versions', 'lexicon']
    for s in steps:
        globals()[s]()
