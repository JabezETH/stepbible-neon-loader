"""Load BradyStephenson/bible-data (BibleData, CC BY 4.0) into Neon as bd_* tables.

usage: python3 load_bibledata.py <bible-data dir> [file stems...]
"""
import csv, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import neon
from load import insert
from load_bible import BOOKS

D = sys.argv[1]
csv.field_size_limit(10**9)

FILES = {  # csv stem -> table
    'BibleData-Book': 'bd_books',
    'BibleData-Reference': 'bd_references',
    'BibleData-Epoch': 'bd_epochs',
    'BibleData-Event': 'bd_events',
    'BibleData-Person': 'bd_people',
    'BibleData-PersonLabel': 'bd_person_labels',
    'BibleData-PersonRelationship': 'bd_person_relationships',
    'BibleData-PersonVerse': 'bd_person_verses',
    'BibleData-PersonVerseTanakh': 'bd_person_verses_tanakh',
    'BibleData-PersonVerseApostolic': 'bd_person_verses_apostolic',
    'BibleData-Place': 'bd_places',
    'BibleData-PlaceLabel': 'bd_place_labels',
    'BibleData-PlaceVerse': 'bd_place_verses',
    'BibleData-Commandments': 'bd_commandments',
    'Ussher-AnnalsOfTheWorld': 'bd_ussher_annals',
    'HitchcocksBibleNamesDictionary': 'bd_hitchcock_names',
    'NavesTopicalDictionary': 'bd_naves_topical',
    'HebrewStrongs': 'bd_hebrew_strongs',
    'AlamoPolyglot': 'bd_polyglot',
}

REF = re.compile(r'^([1-3]?[A-Z]{2,3})\s+(\d+):(\d+)')


def snake(h):
    h = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '_', h.strip()).lower()
    return re.sub(r'[^a-z0-9]+', '_', h).strip('_') or 'col'


def load(stem, table, usx2step):
    path = os.path.join(D, stem + '.csv')
    rd = csv.reader(open(path, encoding='utf-8-sig', errors='replace'))
    header = next(rd)
    cols, seen = [], {}
    for h in header:
        c = snake(h)
        if c == 'id': c = 'source_id'
        seen[c] = seen.get(c, 0) + 1
        cols.append(c if seen[c] == 1 else f'{c}_{seen[c]}')
    # STEP book/chapter/verse for verse-keyed tables, so they join to bible_verses
    has_bcv = 'book_id' in cols and 'chapter' in cols and 'verse' in cols and stem != 'BibleData-Book'
    has_ref = 'reference_id' in cols and not has_bcv
    extra = ['book', 'chapter_n', 'verse_n'] if (has_bcv or has_ref) else []
    neon.query(f'drop table if exists {table}')
    neon.query(f'create table {table} (row_id serial primary key, ' +
               ', '.join(f'"{c}" text' for c in cols) +
               (', book text, chapter_n int, verse_n int' if extra else '') + ')')
    rows = []
    for r in rd:
        if not any(x.strip() for x in r): continue
        r += [''] * (len(cols) - len(r))
        row = {c: (v.strip() or None) for c, v in zip(cols, r[:len(cols)])}
        if has_bcv:
            try:
                row['book'] = BOOKS[int(row['book_id']) - 1]
                row['chapter_n'], row['verse_n'] = int(row['chapter']), int(row['verse'])
            except (TypeError, ValueError, IndexError):
                row['book'] = row['chapter_n'] = row['verse_n'] = None
        elif has_ref:
            m = REF.match(row.get('reference_id') or '')
            row['book'] = usx2step.get(m.group(1)) if m else None
            row['chapter_n'] = int(m.group(2)) if m else None
            row['verse_n'] = int(m.group(3)) if m else None
        rows.append(row)
    insert(table, rows, 2_000_000)
    if extra:
        neon.query(f'create index on {table} (book, chapter_n, verse_n)')
    for k in ('person_id', 'place_id', 'epoch_id', 'event_id', 'name', 'person_id_1'):
        if k in cols:
            neon.query(f'create index on {table} ("{k}")')


if __name__ == '__main__':
    # USX book codes (GEN, EXO, ... REV) -> STEP codes, via BibleData-Reference's book_id (1-66)
    usx2step = {}
    for r in csv.DictReader(open(os.path.join(D, 'BibleData-Reference.csv'), encoding='utf-8-sig')):
        usx2step.setdefault(r['usx_code'], BOOKS[int(r['book_id']) - 1])
    stems = sys.argv[2:] or list(FILES)
    for stem in stems:
        load(stem, FILES[stem], usx2step)
    if not sys.argv[2:]:
        neon.query("alter table bd_ussher_annals add column if not exists search tsvector generated always as (to_tsvector('english', coalesce(event,''))) stored")
        neon.query('create index if not exists bd_ussher_annals_search_idx on bd_ussher_annals using gin (search)')
        for a, b, c in [
            ('bd_epochs', 'BradyStephenson/bible-data: Epoch, Event, Person*, Place*, Commandments, Reference, Book',
             'BibleData chronology (reigns, prophets, judges, lifespans; dated events with calculations), people, family relationships, '
             'person/place labels and verse links, 613 commandments'),
            ('bd_ussher_annals', 'BradyStephenson/bible-data: Ussher-AnnalsOfTheWorld.csv', "James Ussher's Annals of the World (1650), every paragraph dated"),
            ('bd_hitchcock_names', 'BradyStephenson/bible-data: HitchcocksBibleNamesDictionary.csv', "Hitchcock's Bible Names Dictionary (name meanings)"),
            ('bd_polyglot', 'BradyStephenson/bible-data: AlamoPolyglot.csv',
             'Parallel texts: World English Bible, KJV, Leningrad Codex, JPS 1917, Codex Alexandrinus, Brenton LXX, Samaritan Pentateuch (+English), Onkelos (+English)'),
        ]:
            neon.query('insert into data_sources values ($1,$2,$3,$4) on conflict (name) do update set source_file=excluded.source_file, '
                       'description=excluded.description, licence=excluded.licence', [a, b, c, 'BibleData (Brady Stephenson), CC BY 4.0; underlying texts public domain'])
        print('data_sources updated')
