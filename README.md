# STEPBible → Neon Postgres loader

Loads STEPBible's open data into a Neon Postgres database, using Neon's HTTPS SQL endpoint
(no Postgres driver or port 5432 needed). Python 3 standard library only.

## Sources

| Script | Source | Tables |
|---|---|---|
| `load.py` (+ `schema.sql`) | [STEPBible/step](https://github.com/STEPBible/step) `step-core-data/src/main/resources/com/tyndalehouse/step/core/data/create` | `lexicon`, `lexicon_specific_forms`, `augmented_strongs`, `alternative_translations`, `nave_topics`, `dictionary_entries`, `morphology_robinson`, `translation_tips`, `places`, `genealogy`, `timeline_events`, `timeline_hotspots`, `bible_versions_info`, `version_documents`, `data_sources` |
| `load_bible.py` | [STEPBible/STEPBible-Data](https://github.com/STEPBible/STEPBible-Data) `Translators Amalgamated OT+NT` (TAHOT, TAGNT) | `bible_books`, `bible_words`, `bible_verses` |
| `load_places_dict.py` | [openbibleinfo/Bible-Geocoding-Data](https://github.com/openbibleinfo/Bible-Geocoding-Data) `data/*.jsonl`, [robertrouse/theographic-bible-metadata](https://github.com/robertrouse/theographic-bible-metadata) `CSV/` | `ob_places`, `ob_locations`, `ob_place_locations`, `ob_place_verses`, `ob_geometry`, `ob_images`, `ob_sources`, `easton_dictionary`, `theo_places`, `theo_people`, `theo_events`, `theo_people_groups`, `theo_definitions` |
| `load_bibledata.py` | [BradyStephenson/bible-data](https://github.com/BradyStephenson/bible-data) (all CSVs) | `bd_polyglot` (WEB, KJV, JPS, Brenton, Leningrad, Alexandrinus, Samaritan Pentateuch, Onkelos), `bd_epochs`, `bd_events`, `bd_ussher_annals`, `bd_people`, `bd_person_relationships`, `bd_person_verses*`, `bd_places`, `bd_place_verses`, `bd_hitchcock_names`, `bd_commandments`, … |
| `load_rest.py` | STEPBible-Data: Lexicons, Morphology codes, Proper Nouns, Versification, Tagged-Bibles | `stepbible_lexicons`, `morphology_codes`, `morphology_brief_codes`, `proper_names`, `proper_name_forms`, `versification_mappings`, `esv_tags`, `arabic_verses`, `arabic_words` |

All book columns use STEP's codes (`Gen`, `Exo`, … `Rev`) and join to `bible_books`.
`bible_words.main_strong` joins to `lexicon.strong_detail`.

## Run

```bash
export NEON_DATABASE_URL='postgresql://USER:PASSWORD@ep-xxxx.REGION.aws.neon.tech/stepbible?sslmode=require'
git clone --depth 1 https://github.com/STEPBible/step
git clone --depth 1 https://github.com/STEPBible/STEPBible-Data

python3 -c "import re,neon; [neon.query(s) for s in [x.strip() for x in re.sub(r'--[^\n]*','',open('schema.sql').read()).split(';') if x.strip()]]"
python3 load.py step/step-core-data/src/main/resources/com/tyndalehouse/step/core/data/create
python3 load_bible.py "STEPBible-Data/Translators Amalgamated OT+NT"
python3 load_rest.py STEPBible-Data

# places + dictionary (run after load_rest.py, which creates proper_names)
git clone --depth 1 https://github.com/openbibleinfo/Bible-Geocoding-Data
git clone --depth 1 https://github.com/robertrouse/theographic-bible-metadata
python3 load_places_dict.py Bible-Geocoding-Data theographic-bible-metadata

# chronology, family relationships, parallel texts
git clone --depth 1 https://github.com/BradyStephenson/bible-data
python3 load_bibledata.py bible-data
```

Each table is truncated before it is loaded, so a step can be re-run on its own,
e.g. `python3 load.py <dir> nave` or `python3 load_rest.py STEPBible-Data arabic`.

## Querying with Claude

`.claude/skills/stepbible-db/SKILL.md` describes the tables, joins, conventions and example queries.
It loads automatically in Claude Code sessions that include this repo; you can also upload it as a skill in claude.ai
(Settings → Capabilities → Skills) so any chat with the Neon connector can use it.

## Licences

Each table's source and licence are recorded in the `data_sources` table. Most STEPBible data is CC BY 4.0
(attribute Tyndale House and STEPBible.org). Note: the ESV tags are CC BY-NC (non-commercial),
the Arabic SVD data is CC BY-SA, OpenBible geocoding and BibleData are CC BY 4.0, Theographic data is CC BY-SA 4.0 (its `theo_definitions` are AI-generated), the timelines are copyright Tyndale House, and the ESV preface is copyright Crossway.
