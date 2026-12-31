-- CCRI-02: database foundation. Application data is backend-only.
-- This migration is applied once through Supabase's migration history.
create schema if not exists extensions;
create extension if not exists vector with schema extensions;

-- Avoid silently depending on an extension installed into a different schema.
do $$
begin
  if (select extnamespace::regnamespace::text from pg_extension where extname = 'vector')
      <> 'extensions' then
    raise exception 'vector must be installed in extensions; review the existing installation';
  end if;
end;
$$;

create schema ccri;
revoke all on schema ccri from public, anon, authenticated;
grant usage on schema ccri to service_role;
grant usage on schema extensions to service_role;
alter default privileges in schema ccri revoke all on tables from public, anon, authenticated;
alter default privileges in schema ccri revoke all on sequences from public, anon, authenticated;
alter default privileges in schema ccri revoke execute on functions from public, anon, authenticated;

create table ccri.sources (
  id uuid primary key default gen_random_uuid(),
  source_key text not null check (length(btrim(source_key)) > 0),
  corpus_mode text not null check (corpus_mode in ('demo', 'institutional')),
  category text not null check (category in (
    'overview', 'staff', 'research_themes', 'projects', 'publications',
    'internships', 'faqs', 'contacts'
  )),
  title text not null check (length(btrim(title)) > 0),
  owner_label text,
  archived_at timestamptz,
  created_at timestamptz not null default now(),
  unique (corpus_mode, source_key)
);

create table ccri.source_versions (
  id uuid primary key default gen_random_uuid(),
  source_id uuid not null references ccri.sources(id) on delete restrict,
  version_label text not null check (length(btrim(version_label)) > 0),
  content_sha256 text not null check (content_sha256 ~ '^[a-f0-9]{64}$'),
  source_uri text not null check (length(btrim(source_uri)) > 0),
  processing_status text not null default 'pending'
    check (processing_status in ('pending', 'processing', 'ready', 'failed')),
  review_status text not null default 'not_submitted'
    check (review_status in ('not_submitted', 'pending', 'changes_requested', 'approved', 'rejected')),
  reviewed_by uuid,
  reviewed_at timestamptz,
  approval_evidence text,
  publication_status text not null default 'unpublished'
    check (publication_status in ('unpublished', 'published', 'archived')),
  published_by uuid,
  published_at timestamptz,
  created_at timestamptz not null default now(),
  unique (source_id, version_label),
  unique (source_id, content_sha256),
  check (review_status <> 'approved' or (
    reviewed_by is not null and reviewed_at is not null
    and nullif(btrim(approval_evidence), '') is not null
  )),
  check (publication_status <> 'published' or (
    processing_status = 'ready' and review_status = 'approved'
    and published_by is not null and published_at is not null and published_at >= reviewed_at
  ))
);

-- A replacement must retire the previous published version in the same transaction.
create unique index source_one_published_version
  on ccri.source_versions (source_id) where publication_status = 'published';

create table ccri.passages (
  id uuid primary key default gen_random_uuid(),
  source_version_id uuid not null references ccri.source_versions(id) on delete restrict,
  ordinal integer not null check (ordinal > 0),
  content text not null check (length(btrim(content)) > 0),
  citation_location text not null check (length(btrim(citation_location)) > 0),
  page_number integer check (page_number > 0),
  search_text tsvector generated always as (to_tsvector('english'::regconfig, content)) stored,
  created_at timestamptz not null default now(),
  unique (source_version_id, ordinal)
);
create index passages_search_text on ccri.passages using gin (search_text);

create table ccri.ingestion_runs (
  id uuid primary key default gen_random_uuid(),
  source_version_id uuid not null references ccri.source_versions(id) on delete restrict,
  idempotency_key text not null unique check (length(btrim(idempotency_key)) > 0),
  status text not null default 'queued' check (status in ('queued', 'running', 'succeeded', 'failed')),
  attempt integer not null default 1 check (attempt > 0),
  error_code text,
  started_at timestamptz,
  finished_at timestamptz,
  created_at timestamptz not null default now(),
  check (status <> 'running' or started_at is not null),
  check (status not in ('succeeded', 'failed') or (
    started_at is not null and finished_at is not null and finished_at >= started_at
  )),
  check (status <> 'failed' or nullif(btrim(error_code), '') is not null)
);
create index ingestion_runs_source_version on ccri.ingestion_runs (source_version_id);

-- Model choice is deliberately unset. Register an exact model/revision and dimension
-- before embedding content. Different configurations never share one identity.
create table ccri.embedding_models (
  id uuid primary key default gen_random_uuid(),
  provider text not null check (length(btrim(provider)) > 0),
  model_revision text not null check (length(btrim(model_revision)) > 0),
  dimensions integer not null check (dimensions between 1 and 16000),
  created_at timestamptz not null default now(),
  unique (provider, model_revision, dimensions),
  unique (id, dimensions)
);

create table ccri.passage_embeddings (
  passage_id uuid not null references ccri.passages(id) on delete restrict,
  embedding_model_id uuid not null,
  dimensions integer not null,
  embedding extensions.vector not null,
  created_at timestamptz not null default now(),
  primary key (passage_id, embedding_model_id),
  foreign key (embedding_model_id, dimensions)
    references ccri.embedding_models(id, dimensions) on delete restrict,
  check (extensions.vector_dims(embedding) = dimensions)
);
create index passage_embeddings_model on ccri.passage_embeddings (embedding_model_id);
-- A dimension-specific vector index and retrieval functions belong to CCRI-07.

-- Preserve citation identity and the fingerprint used for repeat ingestion.
create function ccri.guard_version_identity() returns trigger
language plpgsql set search_path = '' as $$
begin
  if row(new.id, new.source_id, new.version_label, new.content_sha256, new.source_uri)
      is distinct from
     row(old.id, old.source_id, old.version_label, old.content_sha256, old.source_uri) then
    raise exception 'Source version identity is immutable; create a new version';
  end if;
  return new;
end;
$$;
create trigger source_version_identity before update on ccri.source_versions
  for each row execute function ccri.guard_version_identity();

-- No browser/database API access yet, including for ordinary signed-in users.
-- Public chat will call FastAPI; service-role credentials bypass RLS and must stay server-side.
alter table ccri.sources enable row level security;
alter table ccri.source_versions enable row level security;
alter table ccri.passages enable row level security;
alter table ccri.ingestion_runs enable row level security;
alter table ccri.embedding_models enable row level security;
alter table ccri.passage_embeddings enable row level security;
revoke all on all tables in schema ccri from public, anon, authenticated;
revoke all on all sequences in schema ccri from public, anon, authenticated;
revoke all on all functions in schema ccri from public, anon, authenticated;
grant select, insert, update, delete on all tables in schema ccri to service_role;

comment on schema ccri is
  'Backend-only CCRI corpus. Do not expose through PostgREST. No public/admin APIs exist yet.';
comment on table ccri.passage_embeddings is
  'pgvector storage with enforced model dimensions. Filter model, corpus and publication before retrieval.';
