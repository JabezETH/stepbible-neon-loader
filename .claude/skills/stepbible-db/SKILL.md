---
name: stepbible-db
description: Query the STEP Bible Postgres database on Neon (project long-heart-15579518, database stepbible). Use whenever a question needs Bible text (English WEB/KJV/JPS/Brenton, Hebrew, Greek, Arabic, Aramaic Targum, Samaritan Pentateuch), word studies, Strong's numbers, lexicon definitions, grammar/morphology codes, biblical people, places and their map coordinates, Easton's Bible Dictionary, genealogies and family relationships, chronology (reigns of kings, judges, prophets, dated events, Ussher's Annals), name meanings, Nave's topics, cross-tradition verse numbering, or translation tips — or when the user mentions STEP Bible, STEPBible data, or "the Bible database".
---

# STEP Bible database (Neon Postgres)

Open data from STEPBible.org (Tyndale House), OpenBible.info, Theographic and BibleData, loaded by the scripts in this repo.

## Connecting

- **Neon connector (preferred):** call `run_sql` / `run_sql_transaction` with
  `project_id: "long-heart-15579518"` and **`database_name: "stepbible"`**.
  Without `database_name` you hit the empty default `neondb`.
- **From a shell:** `neon.py` in this repo posts SQL to Neon's HTTPS endpoint; it needs `NEON_DATABASE_URL`.
  Never print, commit or paste the connection string — it contains the password.
- Free plan: the compute sleeps when idle, so the first query can take a few seconds.
- All data is read-only reference data. Don't write to it unless the user asks; reloads go through the loader scripts.

## Conventions — read before writing SQL

- **Books** use STEP 3-letter codes everywhere: `Gen Exo Lev Num Deu Jos Jdg Rut 1Sa 2Sa 1Ki 2Ki 1Ch 2Ch Ezr Neh Est Job Psa Pro Ecc Sng Isa Jer Lam Ezk Dan Hos Jol Amo Oba Jon Mic Nam Hab Zep Hag Zec Mal Mat Mrk Luk Jhn Act Rom 1Co 2Co Gal Eph Php Col 1Th 2Th 1Ti 2Ti Tit Phm Heb Jas 1Pe 2Pe 1Jn 2Jn 3Jn Jud Rev`.
  Note `Jhn` (not John), `Mrk`, `Ezk`, `Jol`, `Nam`, `Sng`, `Php`, `Jud` (=Jude). `bible_books` has `book_order` 1–66 and `testament`.
- **Verse tables join on `(book, chapter, verse)`** (integers), English/KJV versification:
  `bible_verses`, `bible_words`, `arabic_verses`, `arabic_words`, `esv_tags`, `ob_place_verses`.
  BibleData tables (`bd_polyglot`, `bd_person_verses`, `bd_place_verses`, …) use **`(book, chapter_n, verse_n)`** instead. Order with `bible_books.book_order` (also on `bible_verses`).
- **Free-text reference columns** in other tables keep their source format — match with `LIKE`/regex, not joins:
  `nave_topics.refs` `Exo.6:16-20; Jos.21:4,10` · `places.verses` `Josh 13:3, 1 Sam 5:10` · `translation_tips.reference` and
  `alternative_translations.reference` `Gen 1:1` · `augmented_strongs.refs` `Luke.1.5` · `timeline_events.refs` `Gen.1-11` ·
  `proper_names.all_refs` `Gen.11.26; ...` · `versification_mappings` `Gen.31:55` · BibleData `reference_id` / `*_reference_id` `1KI 16:29` (USX codes).
- **Strong's numbers** are "disambiguated": `H0430G`, `G2424G` (4 digits, zero-padded, optional letter suffix).
  `lexicon.strong_detail` is the exact form; `lexicon.strong` is the plain number (`H0430`). One plain number can have several detailed entries.
- **`bible_words.in_main_text`** — true for the standard reading (OT: Leningrad Codex + Qere; NT: NA27/28).
  Other rows are variants (e.g. KJV/TR-only words, `word_type` K/O). Filter on it unless the user asks about variants.
  `bible_verses` is built from main-text words only, so TR-only verses (Mat.17.21, Mat.18.11, Mat.23.14, …) have `word_count = 0` and null text.
- **Psalm titles are verse 0** in `bible_verses`/`bible_words` (e.g. Psa.23.0 "a psalm of David"); Arabic and ESV tables have no verse 0,
  so use a `left join` from `bible_verses` and filter `verse > 0` when counting verses.
- **Hebrew `original`** in `bible_words` separates morphemes with `/` (`בְּ/רֵאשִׁ֖ית`); `bible_verses.original_text` has them joined.
  `translation` is a literal gloss (`in/ beginning`), not a readable translation. **For readable English use `bd_polyglot`**
  (`world_english_bible_web`, `king_james_bible_kjv`, `jewish_publication_society_jps` for the OT, `brenton` for the Greek OT).
- Lexicon `definition` / `stepbible_lexicons.definition` contain HTML (`<b>`, `<br>`, `<ref=...>`). Strip tags for display.
- `fields` / `details` / `parsing_fields` / `options` are `jsonb` holding every original source field; use `->>'Key'`.

## Tables

Bible text (STEPBible-Data, CC BY):
- `bible_books` (66): book, book_order, testament
- `bible_verses` (31,215): book, chapter, verse, testament, book_order, original_text, english_gloss, word_count, search (tsvector on english_gloss)
- `bible_words` (447,628): testament, book, chapter, verse, alt_ref (Hebrew/Greek numbering if different), word_num, word_type, in_main_text,
  original, translit, translation, strongs (raw, OT `H9003/{H7225G}`), **main_strong** (key lexeme → `lexicon.strong_detail`), grammar,
  meaning_variants, spelling_variants, strong_instance, alt_strongs, conjoin, expanded_strongs (OT), dictionary_gloss, editions, spanish, sub_meaning (NT)
- `arabic_verses` (31,102): book, chapter, verse, text (Smith & Van Dyck), osis (markup with `<w lemma="strong:H7225">`)
- `arabic_words` (382,872): book, chapter, verse, word_num, arabic, strongs, source_word (Heb/Grk), lexicon_form, gloss, translit, grammar, source_word_num
- `esv_tags` (31,219): book, chapter, verse, tags jsonb `[{"words":"04+05","strongs":"<08414>"}]` — ESV word positions → Strong's (5-digit, no H/G; OT=Hebrew, NT=Greek). **CC BY-NC.** No ESV text.

Lexicons and grammar:
- `lexicon` (22,722): strong_detail PK, strong, language (greek|hebrew), lemma, translit, gloss, word_type, frequency, short_def, brief_def,
  definition (Mounce for Greek, BDB for Hebrew), lexical_group, related_numbers, fields jsonb (every source field: LSJ, Abbott-Smith, es_/zh_ glosses, …), search tsvector
- `stepbible_lexicons` (33,751): source (TBESG brief Greek | TBESH brief Hebrew | TFLSJ full LSJ), estrong, dstrong, ustrong, lemma, translit, morph, gloss, definition
- `lexicon_specific_forms` (104,342): strong, form — inflected forms → Strong's
- `augmented_strongs` (4,607): augmented_strong, refs, lxx_refs
- `morphology_codes` (2,565): language, code (`V-PAI-3S`, `HVqp3ms`), parsing, parsing_fields jsonb, english, meaning, example — decode `bible_words.grammar`
  (OT grammar like `HR/Ncfsa` strings several codes with `/`; the first letter is H/A for Hebrew/Aramaic)
- `morphology_brief_codes` (178): language, code (`G:N-M`), example, meaning — decode `stepbible_lexicons.morph`
- `morphology_robinson` (1,645): code, function, tense, voice, mood, person, grammatical_case, number, gender, extra, fields

People, places, topics:
- `proper_names` (4,248): unique_name PK (`David@Rut.4.17-Rev` = name @ first ref - last book), ustrong, category (PERSON(s) | PLACE | PLACE+PERSON | OTHER | EXCLUDED OTHER),
  description, details jsonb (people: parents, siblings, partners, offspring, tribe_or_nation; places: openbible_name, founder_or_origin, people_living_there, google_map_url, geographical_area),
  summary (HTML), type, all_names, all_dstrongs, all_refs, ref_count, briefest, brief, short, article, ambiguity
- `proper_name_forms` (5,614): unique_name → proper_names, significance (Named, Spelled, Aramaic, Greek, …), form_name, dstrong, translated, first_refs
- `places` (913): name, root, lat, lon, verses, comment — the **old 2007** OpenBible list; prefer `ob_places`
- **OpenBible Bible Geocoding (current, CC BY)** — prefer these for locations:
  - `ob_places` (1,342 ancient places): id, name (**numbered when ambiguous: `Bethlehem 1`, `Ai 1`** — use `ilike 'name%'`), url_slug,
    types, comment, verse_count, best_location_id, best_score (0–1000 confidence), lat, lon (of the best identification),
    proper_name (→ `proper_names.unique_name`, 1,034 linked), step_unique_name (OpenBible's raw form), wikidata_id,
    translation_names, identifications jsonb (every proposal with reasoning), raw jsonb
  - `ob_place_verses` (8,742): place_id → ob_places, book, chapter, verse (STEP codes; joins to `bible_verses`), name_types, translations
  - `ob_locations` (1,596 modern sites): id, name, type, class, land_or_water, lat, lon, precision_type, precision_description, coordinates_source
  - `ob_place_locations` (4,314): place_id, location_id, score — **all candidate sites** for a place (uncertain places have several, e.g. Ai: Et Tell 522, Khirbet el Maqatir 75)
  - `ob_geometry`, `ob_images` (credits/licences), `ob_sources` (441 scholarly sources) — metadata as `raw` jsonb. Polygon/river shapes are not loaded.
  - Web pages: `https://www.openbible.info/geo/ancient/<url_slug>`
- **Easton's Bible Dictionary** `easton_dictionary` (6,519): term_label, dict_text (Markdown links like `[Gen. 35:16](/gen#Gen.35.16)`), item_num,
  person_lookup → `theo_people.person_lookup`, place_lookup → `theo_places.place_lookup`, search tsvector. One term can have several entries (Bethlehem has 3).
- **Theographic** (CC BY-SA): `theo_places` (1,296: place_lookup, display_title, feature_type, latitude, longitude, open_bible_lat/long, eastons, dict_text, verses, …),
  `theo_people` (3,068: person_lookup, name, gender, birth_year, death_year, mother, father, partners, children, siblings, dict_text, …),
  `theo_events` (501: title, start_date, duration, participants, locations, verses, …), `theo_people_groups` (23). All columns are text;
  link columns hold Theographic ids (comma-separated).
  `theo_definitions` (4,863) is **AI-generated** (see model, status, confidence columns) — label it as such if you use it.
- `genealogy` (40): unique_key, person, father_key, mother_key, reference (small sample)
- `nave_topics` (22,271): entry_root, header, refs, see_alternate, search tsvector — Nave's Topical Bible
- `dictionary_entries` (4): Easton sample only — use `easton_dictionary`
- `timeline_events` (971): id, name, from_date, to_date (negative = BC, text), timeline (parent id), event_type, description, refs, enabled_in_step; `timeline_hotspots` (3)
- `alternative_translations` (495): reference, full_text, matching_text, options jsonb
- `translation_tips` (37,082): reference, url

Chronology, people and parallel texts (BibleData by Brady Stephenson, CC BY 4.0) — all columns are text, cast for arithmetic (`bce_year::int`):
- `bd_polyglot` (31,102): book, chapter_n, verse_n, world_english_bible_web, king_james_bible_kjv, leningrad_codex, jewish_publication_society_jps,
  codex_alexandrinus, brenton, samaritan_pentateuch(_english), onkelos_aramaic, onkelos_english. WEB text contains translator notes in `{…}`.
  5 verses (Jhn.7.53, 2Co.13.14, Rom.16.25-27) are numbered differently from `bible_verses`.
- `bd_epochs` (165): epoch_name, epoch_type (Reign 53, Life 52, Prophet 20, Judge 13, Period, Bondage, Exile, …), person_id, start_year_ah, end_year_ah,
  period_length, *_calculation (how each date was derived), *_reference_id, epoch_notes
- `bd_events` (572): event_name, event_type (Begin/End of reigns etc., Birth, Death, Jubilee, Battle, Covenant, …), person_id, event_year_ah,
  person_age_at_event, event_year_calculation, event_location, **bce_year** (BibleData's own dating), **ussher_bce_year**, ussher_am_year, shulman_am_year, event_notes
  — `*_ah` = years from Adam's creation (AH 1). Dates marked `*`/HYPOTHESIS in notes are reconstructions; chronologies differ (Ahab: 874 BC here and in
  `timeline_events`, 918 BC per Ussher) — show which system you quote.
- `bd_ussher_annals` (7,000): am_year, gc_year + gc_bc_ad (e.g. 588 BC), paragraph_nr, event, search tsvector — Ussher's *Annals of the World* (1650)
- `bd_people` (3,009): person_id (e.g. `Ahab_1`), person_name, sex, tribe, unique_attribute; `bd_person_labels` (3,747): names/titles with Hebrew/Greek, meaning, Strong's
- `bd_person_relationships` (5,450): person_id_1, relationship_type (father, son, wife, Creator, …), person_id_2, relationship_category (explicit|inferred), reference_id
- `bd_person_verses` (44,267; also `_tanakh`, `_apostolic`): person_id, person_label, book, chapter_n, verse_n — every verse naming a person
- `bd_places` (118), `bd_place_labels`, `bd_place_verses` (2,091)
- `bd_hitchcock_names` (2,623): name, meaning — Hitchcock's Bible Names Dictionary
- `bd_commandments` (613): the 613 commandments with references, Hebrew/Greek text and Maimonides/Sefer HaChinuch numbering
- `bd_naves_topical`, `bd_hebrew_strongs`, `bd_references`, `bd_books` — supporting/duplicate data (prefer `nave_topics`, `lexicon`)
- Older chronology: `timeline_events` (Tyndale; kings in timelines `T_JudahMonarchy`, `T_IsraelMonarchy`), `theo_events`.

Other:
- `versification_mappings` (22,874): source_type (tradition, e.g. Hebrew, Latin, Greek2), source_ref, standard_ref, action, notes — map verse numbers between traditions
- `bible_versions_info`, `version_documents` (ESV preface HTML, © Crossway)
- `data_sources`: what each table is, its source file and **licence** — check before republishing anything.

## Recipes

```sql
-- A passage: original, gloss, Arabic
select v.chapter, v.verse, v.original_text, v.english_gloss, a.text arabic
from bible_verses v left join arabic_verses a using (book, chapter, verse)
where v.book = 'Psa' and v.chapter = 23 order by v.verse;

-- Word by word with lexicon
select w.word_num, w.original, w.translit, w.translation, w.grammar, l.gloss, l.short_def
from bible_words w left join lexicon l on l.strong_detail = w.main_strong
where (w.book, w.chapter, w.verse) = ('Jhn', 3, 16) and w.in_main_text order by w.word_num;

-- Word study: every occurrence of a lexeme, counted per book
select b.book, count(*) from bible_words w join bible_books b using (book)
where w.main_strong = 'G0026' and w.in_main_text group by b.book, b.book_order order by b.book_order;

-- Find a lexeme by English meaning
select strong_detail, lemma, translit, gloss, frequency from lexicon
where search @@ websearch_to_tsquery('english', 'shepherd') order by frequency desc nulls last limit 10;

-- Decode a grammar code
select code, english, meaning, example from morphology_codes where code in ('V-AAI-3S', 'HVqp3ms');

-- A person: family and references
select unique_name, briefest, short, details->>'parents' parents, details->>'offspring' offspring, ref_count
from proper_names where unique_name ilike 'ruth@%';

-- Topic lookup
select entry_root, header, refs from nave_topics where search @@ websearch_to_tsquery('english', 'forgiveness') limit 20;

-- Verses whose gloss mentions a word
select book, chapter, verse, english_gloss from bible_verses
where search @@ websearch_to_tsquery('english', 'covenant') order by book_order, chapter, verse limit 50;

-- Places named in a verse, with coordinates
select p.name, p.types, p.best_score, p.lat, p.lon from ob_place_verses pv join ob_places p on p.id = pv.place_id
where (pv.book, pv.chapter, pv.verse) = ('Luk', 2, 4) order by p.name;

-- Candidate sites for an uncertain place
select p.name, l.name site, pl.score, l.lat, l.lon from ob_places p
join ob_place_locations pl on pl.place_id = p.id join ob_locations l on l.id = pl.location_id
where p.name = 'Ai 1' order by pl.score desc;

-- Easton's dictionary entry, Markdown links stripped
select term_label, regexp_replace(dict_text, '\[([^]]*)\]\([^)]*\)', '\1', 'g') entry
from easton_dictionary where lower(term_label) = 'bethlehem' order by item_num;

-- Readable English beside the Greek/Hebrew
select p.world_english_bible_web, p.king_james_bible_kjv, v.original_text from bd_polyglot p
join bible_verses v on (v.book, v.chapter, v.verse) = (p.book, p.chapter_n, p.verse_n)
where (p.book, p.chapter_n, p.verse_n) = ('Jhn', 11, 35);

-- Kings of Judah with dates, two chronologies side by side
select e.event_name, e.bce_year, e.ussher_bce_year, e.event_reference_id from bd_events e
where e.event_type = 'Begin' and e.event_name ilike '%king over judah%' order by e.event_year_ah::int;

-- Reigns as eras (start/end in years from creation)
select epoch_name, start_year_ah, end_year_ah, period_length from bd_epochs where epoch_type = 'Reign' order by start_year_ah::int;

-- Ussher's Annals on a topic
select am_year, gc_year || ' ' || gc_bc_ad as date, event from bd_ussher_annals
where search @@ websearch_to_tsquery('english', 'Nebuchadnezzar temple burned') order by row_id;

-- Family of a person
select r.relationship_type, r.person_id_2, r.reference_id from bd_person_relationships r where r.person_id_1 = 'David_1';

-- Meaning of a name
select name, meaning from bd_hitchcock_names where name in ('Elijah', 'Immanuel');

-- Same verse in other numbering traditions
select source_type, source_ref, standard_ref, action from versification_mappings where standard_ref = 'Gen.31:55';
```

## Answering

- Quote the Hebrew/Greek with transliteration and gloss; say that glosses are literal word-by-word renderings, not a translation.
- Cite references in normal form (John 3:16) even though the data uses `Jhn`.
- When reusing data outside the conversation, attribute STEPBible.org / Tyndale House (CC BY 4.0) and respect the per-table licences in `data_sources`.
