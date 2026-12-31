# CCRI database setup

Supabase PostgreSQL with pgvector stores the corpus in the backend-only `ccri` schema.
The hosted development project is **CCRI Chatbot**, reference `kbsymlgsfvgbixvfrdzi`,
under **shadrackbond's Org**, in Singapore (`ap-southeast-1`).
[Open the project](https://supabase.com/dashboard/project/kbsymlgsfvgbixvfrdzi).

## Schema

| Table | Purpose |
| --- | --- |
| `sources` | Stable source IDs/keys, category, owner and independent demo/institutional mode. |
| `source_versions` | Unique content fingerprints, immutable version identity, processing, review and publication evidence. |
| `passages` | Ordered source-version passages with citation locations and generated English full-text search data. |
| `ingestion_runs` | Idempotency keys, attempt/state, timing and safe error codes. |
| `embedding_models` | Exact provider/model revision and dimension configuration; no model is selected or seeded. |
| `passage_embeddings` | pgvector values linked to passages; dimensions must match both the vector and registered model. |

Only one version per source may be published. A published version must be processed,
approved and have reviewer/publisher evidence. Unchanged content and duplicate passage
ordinals are rejected by unique constraints; an ingestion caller must handle these as
idempotent reprocessing. Application ingestion and source lifecycle operations are later work.

The `vector` extension lives in `extensions`. Its unconstrained `vector` column allows
the embedding decision to remain open while dimension checks prevent mismatches. Exact
distance operations work now. Model-specific vector indexes, eligibility filtering and
hybrid retrieval are part of [CCRI-07](https://github.com/shadrackbond/AI-RL-Chatbot/issues/7).

## Access boundary

All six tables have RLS enabled. `anon` and `authenticated` have no schema/table grants
and no allowing policies. This is deliberate: the browser calls FastAPI, not corpus
tables. Supabase's informational `rls_enabled_no_policy` notices reflect this deny-all
design, not missing public policies. See the [linter explanation](https://supabase.com/docs/guides/database/database-linter?lint=0008_rls_enabled_no_policy).

Keep `ccri` out of exposed Data API schemas. `service_role` has backend data privileges
and bypasses RLS; direct owner connections do too. Future FastAPI handlers must validate
administrator identity and apply corpus/publication filters before reading or writing.
No administrator, public search or content-management endpoint is introduced here.

## Local Supabase

Requires Node.js 22.13+, Docker and the pinned Supabase CLI, invoked below through npx.
From the repository root:

```bash
npx --yes supabase@3.8.0 start
npx --yes supabase@3.8.0 db reset
```

CLI v3 targets local development unless `--remote` is supplied. `db reset` erases
the **local development database** and reapplies migrations.
Use it only on disposable local data. No seed documents or synthetic model settings
are added. The frontend/API scaffold still starts without database credentials.

For a new migration, use `npx --yes supabase@3.8.0 migration new descriptive_name`.
Commit migration files rather than editing an already-applied migration.

## Hosted migration history

The checked-in migrations were applied to the CCRI development project through the
Supabase connection. Their timestamps match the recorded remote versions, so a later
CLI push will not try to recreate the schema. Review remote changes before deploying.

For a developer's CLI session, sign in and link the intended development project:

```bash
npx --yes supabase@3.8.0 login
npx --yes supabase@3.8.0 link --project-ref kbsymlgsfvgbixvfrdzi
npx --yes supabase@3.8.0 migration list --remote
npx --yes supabase@3.8.0 db push --remote --dry-run
```

After reviewing the dry run, `npx --yes supabase@3.8.0 db push --remote` applies new
migrations to that linked project. Never reset the hosted project to run tests.

## Backend connection check

Copy `backend/.env.example` to `backend/.env` if needed. In the Supabase dashboard's
**Connect** dialog, obtain the direct or session-pooler PostgreSQL URI, URL-encode the
password and set `CCRI_DATABASE_URL` in that local/server environment only. Require
TLS for hosted connections. The MCP connection does not provide the database password;
no hosted database password has been written into this repository or workspace.

From `backend/`:

```bash
uv sync --frozen
uv run --frozen python -m app.database
```

The read-only command reports `ready` and the vector version, or a redacted
`not_configured`, `schema_not_ready` or `unavailable` result with exit status 1.
It uses bounded connection/query timeouts and disables prepared statements for
pooler compatibility. It never applies migrations. `/health` remains process liveness.

## Integration checks

Against the local Supabase database, set `CCRI_TEST_DATABASE_URL` to the **local**
PostgreSQL URI from `supabase status`. From `backend/`, run:

```bash
uv run --frozen python ../supabase/tests/run_database_tests.py
```

CI uses a fresh PostgreSQL 17 + pgvector container and adds
`--initialize-empty-local` to create test roles and replay all migrations. This
bootstrap is only for a new local test database; it does not emulate Supabase Auth or
the Data API. The runner refuses remote hosts.

The SQL suite checks vector similarity/dimensions, foreign keys, source/content
uniqueness, citation identity, publication constraints, full-text data, ingestion keys,
and actual anonymous/authenticated/server-role behaviour. It temporarily grants table
access to test RLS independently, then rolls back all fixtures and grants. The same
suite was run against the hosted development project; no fixtures are retained.

References: [pgvector](https://supabase.com/docs/guides/database/extensions/pgvector),
[migrations](https://supabase.com/docs/guides/local-development/database-migrations),
[RLS](https://supabase.com/docs/guides/database/postgres/row-level-security).
