"""Load OpenBible.info Bible Geocoding Data and Theographic Bible Metadata (Easton's dictionary,
places, people, events) into Neon.

usage: python3 load_places_dict.py <Bible-Geocoding-Data dir> <theographic-bible-metadata dir> [steps...]
"""
import csv, json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import neon
from load import insert
from load_rest import OSIS2STEP

OB, THEO = sys.argv[1], sys.argv[2]
csv.field_size_limit(10**9)
nz = lambda v: (v if not isinstance(v, str) else v.strip()) or None

SCHEMA = """
create table if not exists ob_places (
  id text primary key,                 -- OpenBible ancient place id, e.g. aea17b7
  name text not null,                  -- friendly_id, e.g. Abana
  url_slug text,                       -- https://www.openbible.info/geo/ancient/<url_slug>
  types text,                          -- river, settlement, region, ...
  comment text,
  verse_count int,
  best_location_id text,               -- highest-scoring modern identification (ob_locations.id)
  best_score int,                      -- 0-1000 confidence of that identification
  lon double precision, lat double precision,  -- coordinates of the best identification
  step_unique_name text,               -- STEP TIPNR name as OpenBible gives it (without the -LastBook suffix)
  wikidata_id text,
  translation_names jsonb,             -- name as spelled in each translation, with counts
  identifications jsonb,               -- every proposed identification with scores and reasoning
  linked_data jsonb,
  raw jsonb not null                   -- full source record
);
create index if not exists ob_places_name_idx on ob_places (lower(name));
create index if not exists ob_places_step_idx on ob_places (step_unique_name);

create table if not exists ob_locations (
  id text primary key,                 -- modern location id, e.g. m39ac0b
  name text not null,
  url_slug text,                       -- https://www.openbible.info/geo/modern/<url_slug>
  type text, class text, land_or_water text, geometry text,
  lon double precision, lat double precision,
  precision_type text, precision_description text,
  coordinates_source jsonb,
  names jsonb,
  raw jsonb not null
);

create table if not exists ob_place_locations (
  place_id text not null,              -- ob_places.id
  location_id text not null,           -- ob_locations.id
  score int,                           -- 0-1000 confidence that the place is at this location
  primary key (place_id, location_id)
);
create index if not exists ob_place_locations_loc_idx on ob_place_locations (location_id);

create table if not exists ob_place_verses (
  place_id text not null,              -- ob_places.id
  book text, chapter int, verse int,   -- STEP book codes; joins to bible_verses
  osis text,
  name_types jsonb,                    -- how the place is mentioned in the verse
  translations text                    -- translations that name the place here
);
create index if not exists ob_place_verses_ref_idx on ob_place_verses (book, chapter, verse);
create index if not exists ob_place_verses_place_idx on ob_place_verses (place_id);

create table if not exists ob_geometry (id text primary key, name text, format text, geometry text, land_or_water text, source text, raw jsonb not null);
create table if not exists ob_images (id text primary key, credit text, license text, url text, raw jsonb not null);
create table if not exists ob_sources (id text primary key, name text, type text, year text, raw jsonb not null);
"""


def lonlat(s):
    try:
        lon, lat = (float(x) for x in s.split(','))
        return lon, lat
    except Exception:
        return None, None


def jl(name):
    return [json.loads(l) for l in open(os.path.join(OB, 'data', name + '.jsonl'), encoding='utf-8') if l.strip()]


def openbible():
    modern = jl('modern')
    mod_ll = {}
    locs = []
    for m in modern:
        lon, lat = lonlat(m.get('custom_lonlat') or m.get('lonlat') or '')
        mod_ll[m['id']] = (lon, lat)
        p = m.get('precision') or {}
        locs.append(dict(id=m['id'], name=m['friendly_id'], url_slug=m.get('url_slug'), type=m.get('type'), class_=None,
                         land_or_water=m.get('land_or_water'), geometry=m.get('geometry'), lon=lon, lat=lat,
                         precision_type=p.get('type'), precision_description=p.get('description'),
                         coordinates_source=m.get('coordinates_source'), names=m.get('names'), raw=m))
    for l in locs:
        l['class'] = l.pop('class_') or l['raw'].get('class')

    places, links, verses = [], [], []
    for a in jl('ancient'):
        if isinstance(a.get('extra'), str):
            try: a['extra'] = json.loads(a['extra'])
            except ValueError: pass
        assoc = a.get('modern_associations') or {}
        for mid, v in assoc.items():
            links.append(dict(place_id=a['id'], location_id=mid, score=v.get('score')))
        best = max(assoc.items(), key=lambda kv: kv[1].get('score') or 0, default=(None, {}))
        lon, lat = mod_ll.get(best[0], (None, None))
        if lon is None:  # fall back to the first resolution's point
            for ident in a.get('identifications') or []:
                for r in ident.get('resolutions') or []:
                    if r.get('lonlat'):
                        lon, lat = lonlat(r['lonlat']); break
                if lon is not None: break
        ld = a.get('linked_data') or {}
        step = next((v['id'] for v in ld.values() if isinstance(v, dict) and '@' in str(v.get('id', ''))), None)
        wd = next((v['id'] for v in ld.values() if isinstance(v, dict) and re.fullmatch(r'Q\d+', str(v.get('id', '')))), None)
        vs = a.get('verses') or []
        for v in vs:
            m = re.match(r'^([1-3]?[A-Za-z]+)\.(\d+)\.(\d+)', v.get('osis', ''))
            verses.append(dict(place_id=a['id'], book=OSIS2STEP.get(m.group(1)) if m else None,
                               chapter=int(m.group(2)) if m else None, verse=int(m.group(3)) if m else None,
                               osis=v.get('osis'), name_types=v.get('instance_types'), translations=' '.join(v.get('translations') or []) or None))
        places.append(dict(id=a['id'], name=a['friendly_id'], url_slug=a.get('url_slug'), types=', '.join(a.get('types') or []) or None,
                           comment=nz(a.get('comment')), verse_count=len(vs), best_location_id=best[0], best_score=best[1].get('score'),
                           lon=lon, lat=lat, step_unique_name=step, wikidata_id=wd, translation_names=a.get('translation_name_counts'),
                           identifications=a.get('identifications'), linked_data=ld, raw=a))
    insert('ob_places', places, 2_000_000)
    insert('ob_locations', locs)
    insert('ob_place_locations', links)
    insert('ob_place_verses', verses)
    insert('ob_geometry', [dict(id=g['id'], name=g.get('name'), format=g.get('format'), geometry=g.get('geometry'),
                                land_or_water=g.get('land_or_water'), source=g.get('source'), raw=g) for g in jl('geometry')])
    insert('ob_images', [dict(id=i['id'], credit=i.get('credit'), license=json.dumps(i['license']) if isinstance(i.get('license'), (dict, list)) else i.get('license'),
                              url=i.get('url') or i.get('file_url'), raw=i) for i in jl('image')])
    insert('ob_sources', [dict(id=s['id'], name=s.get('display_name'), type=s.get('type'), year=str(s['year']) if s.get('year') else None, raw=s)
                          for s in jl('source')])
    # OpenBible's STEP names omit TIPNR's "-LastBook" suffix: resolve them to proper_names.unique_name
    neon.query("alter table ob_places add column if not exists proper_name text")
    neon.query(r"""update ob_places o set proper_name = (select p.unique_name from proper_names p
        where p.unique_name = o.step_unique_name or p.unique_name like replace(replace(o.step_unique_name, '_', '\_'), '%', '\%') || '-%'
        order by (p.unique_name = o.step_unique_name) desc limit 1) where step_unique_name is not null""")
    neon.query("create index if not exists ob_places_proper_name_idx on ob_places (proper_name)")
    bad = sum(1 for v in verses if v['book'] is None)
    print('verse refs without a STEP book code:', bad)


def snake(h):
    h = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '_', h.strip()).lower()
    return re.sub(r'[^a-z0-9]+', '_', h).strip('_') or 'col'


THEO_TABLES = {  # csv file -> (table, key column for an index)
    'Easton.csv': ('easton_dictionary', 'term_label'),
    'Places.csv': ('theo_places', 'place_lookup'),
    'People.csv': ('theo_people', 'person_lookup'),
    'Events.csv': ('theo_events', 'title'),
    'PeopleGroups.csv': ('theo_people_groups', 'group_name'),
    'Definitions.csv': ('theo_definitions', 'slug'),
}


def theographic():
    for f, (table, key) in THEO_TABLES.items():
        rd = csv.reader(open(os.path.join(THEO, 'CSV', f), encoding='utf-8-sig'))
        header = next(rd)
        cols, seen = [], {}
        for h in header:
            c = snake(h)
            if c in ('id',): c = 'source_id'
            seen[c] = seen.get(c, 0) + 1
            cols.append(c if seen[c] == 1 else f'{c}_{seen[c]}')
        neon.query(f'drop table if exists {table}')
        neon.query(f'create table {table} (row_id serial primary key, ' + ', '.join(f'"{c}" text' for c in cols) + ')')
        if key in cols:
            neon.query(f'create index on {table} (lower("{key}"))')
        rows = []
        for r in rd:
            if not any(x.strip() for x in r): continue
            r += [''] * (len(cols) - len(r))
            rows.append({c: (v.strip() or None) for c, v in zip(cols, r)})
        insert(table, rows, 2_000_000)
    neon.query("""alter table easton_dictionary add column if not exists search tsvector
                  generated always as (to_tsvector('english', coalesce(term_label,'') || ' ' || coalesce(dict_text,''))) stored""")
    neon.query('create index if not exists easton_dictionary_search_idx on easton_dictionary using gin (search)')


SOURCES = [
    ('ob_places', 'openbibleinfo/Bible-Geocoding-Data data/*.jsonl',
     'OpenBible.info Bible Geocoding (2021+): ancient places, modern locations with confidence scores, verse links (ob_place_verses), geometry, images, sources',
     'OpenBible.info, CC BY 4.0 (OpenStreetMap geometry ODbL; images vary)'),
    ('easton_dictionary', 'robertrouse/theographic-bible-metadata CSV/Easton.csv',
     "Easton's Bible Dictionary (1897) via Theographic, linked to theo_people/theo_places", 'Text public domain; Theographic data CC BY-SA 4.0'),
    ('theo_places', 'robertrouse/theographic-bible-metadata CSV/Places.csv, People.csv, Events.csv, PeopleGroups.csv',
     'Theographic places, people, events and people groups with cross-links', 'Theographic, CC BY-SA 4.0'),
    ('theo_definitions', 'robertrouse/theographic-bible-metadata CSV/Definitions.csv',
     'AI-generated summaries of people/places/events (see model, status, confidence columns) - not a published dictionary', 'Theographic, CC BY-SA 4.0'),
]

if __name__ == '__main__':
    steps = sys.argv[3:] or ['schema', 'openbible', 'theographic', 'sources']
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
