-- STEP Bible reference data (from github.com/STEPBible/step, step-core-data)

create table data_sources (
  name text primary key,
  source_file text not null,
  description text,
  licence text
);

create table lexicon (
  strong_detail text primary key,          -- dStrNo, e.g. G0001G, H0001G (disambiguated Strong's)
  strong text not null,                    -- StrNo, e.g. G0001
  language text not null check (language in ('greek','hebrew')),
  lemma text,                              -- STEPUnicodeAccented
  translit text,                           -- STEPTranslit
  gloss text,                              -- StepGloss
  word_type text,                          -- STEP_Type
  frequency int,                           -- StrFreq
  short_def text,
  brief_def text,
  definition text,                         -- MounceMedDef (Greek) / BdbMedDef (Hebrew)
  lexical_group text,                      -- STEP_LexicalGroup
  related_numbers text,                    -- StepRelatedNos2
  fields jsonb not null,                   -- every field of the record, keyed by its original name
  search tsvector generated always as (
    to_tsvector('english', coalesce(gloss,'') || ' ' || coalesce(short_def,'') || ' ' || coalesce(brief_def,'') || ' ' ||
      regexp_replace(coalesce(definition,''), '<[^>]+>', ' ', 'g'))
  ) stored
);
create index lexicon_strong_idx on lexicon (strong);
create index lexicon_gloss_idx on lexicon (lower(gloss));
create index lexicon_search_idx on lexicon using gin (search);
create index lexicon_fields_idx on lexicon using gin (fields jsonb_path_ops);

create table lexicon_specific_forms (
  id serial primary key,
  strong text not null,
  form text not null
);
create index lexicon_specific_forms_strong_idx on lexicon_specific_forms (strong);
create index lexicon_specific_forms_form_idx on lexicon_specific_forms (form);

create table augmented_strongs (
  augmented_strong text primary key,
  refs text,                               -- space-separated OSIS refs, '*' = all other occurrences
  lxx_refs text
);

create table alternative_translations (
  id serial primary key,
  reference text not null,
  full_text text,
  matching_text text,
  options jsonb not null,                  -- [{n, type, alternative, qualifier}]
  fields jsonb not null
);
create index alternative_translations_ref_idx on alternative_translations (reference);

create table nave_topics (
  id serial primary key,
  entry_root text not null,
  header text,
  refs text,
  see_alternate text,
  search tsvector generated always as (to_tsvector('english', coalesce(entry_root,'') || ' ' || coalesce(header,''))) stored
);
create index nave_topics_root_idx on nave_topics (entry_root);
create index nave_topics_search_idx on nave_topics using gin (search);

create table dictionary_entries (
  id serial primary key,
  headword text not null,
  source text,
  class text,
  status text,
  body text,
  all_refs text
);

create table morphology_robinson (
  code text primary key,
  function text, tense text, voice text, mood text, person text,
  grammatical_case text, number text, gender text, extra text,
  fields jsonb not null                    -- every column of the source row
);

create table translation_tips (
  id serial primary key,
  reference text not null,
  url text not null
);
create index translation_tips_ref_idx on translation_tips (reference);

create table places (
  id serial primary key,
  name text not null,                      -- ESV name
  root text,                               -- place it is grouped under / identical to
  lat_raw text, lon_raw text,              -- as in source; '<' or '>' prefixes mark approximate locations
  lat double precision, lon double precision,
  verses text,
  comment text
);
create index places_name_idx on places (name);

create table genealogy (
  id serial primary key,
  unique_key text,
  person text,
  father_key text,
  mother_key text,
  reference text
);

create table timeline_events (
  row_id serial primary key,
  id text,
  name text,
  from_date text, to_date text, from2 text, to2 text,
  importance text, certainty text, flags text,
  timeline text, event_type text,
  description text, refs text, notes text,
  source_file text not null,
  enabled_in_step boolean not null         -- false where index.txt comments the file out
);
create index timeline_events_id_idx on timeline_events (id);

create table timeline_hotspots (
  id serial primary key,
  start_time text, end_time text, scale text, magnify double precision,
  description text, color text
);

create table bible_versions_info (
  version text primary key,
  info text
);

create table version_documents (
  name text primary key,
  html text
);
