# AI-RL-Chatbot

An AI assistant that helps visitors, prospective interns and researchers find research-centre information through answers backed by source citations.

**Status:** The frontend, backend and database foundation are set up. PDF and webpage extraction previews are available; database ingestion and cited chat are next.

## Planned features

- Answer questions about staff, research themes, projects, publications and internships.
- Show citations so users can verify answers.
- Clarify questions or explain when information is unavailable.
- Let administrators maintain source documents.

Initial source content will be clearly labelled fictional demonstration material.

## Tech stack

- **Frontend:** Next.js App Router, TypeScript, Tailwind CSS
- **Backend:** Python, FastAPI
- **Database/search:** Supabase PostgreSQL, pgvector, full-text search
- **AI model (planned):** Gemini

## Getting started

**Prerequisites:** Git, Node.js 22.13+ (24 recommended), Python 3.12+, and uv 0.13.15. Runtime hints are in `frontend/.nvmrc` and `backend/.python-version`; dependency versions are locked.

Start the backend:

```bash
git clone https://github.com/shadrackbond/AI-RL-Chatbot.git
cd AI-RL-Chatbot/backend
cp .env.example .env
uv sync --frozen
uv run --frozen uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

From the repository root in a **second terminal**, start the frontend:

```bash
cd frontend
cp .env.example .env.local
npm ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). The footer should show **Service available**. API health is at [http://localhost:8000/health](http://localhost:8000/health), and interactive API documentation is at [http://localhost:8000/docs](http://localhost:8000/docs).

`NEXT_PUBLIC_API_BASE_URL` selects the browser-visible API URL. `CCRI_CORS_ORIGINS` is a JSON list of allowed browser origins, defaulting to localhost/127.0.0.1 on port 3000. Invalid settings fail validation; restart the affected service after changes. Startup and extraction previews need no database or model credentials. Keep Gemini keys and Supabase secret credentials server-side.

Health reports API process liveness, not database or model readiness.

## Database setup

For a local database, install and start Docker, then run from the repository root:

```bash
npx --yes supabase@3.8.0 start
npx --yes supabase@3.8.0 migration up
npx --yes supabase@3.8.0 status
```

Set `CCRI_DATABASE_URL` in `backend/.env` to the PostgreSQL URI shown by the local CLI. For the hosted CCRI development project, use its dashboard **Connect** dialog to obtain a direct or session-pooler URI; URL-encode the password and include `sslmode=require` or stronger. Keep this setting server-side.

Verify the connection from `backend/`:

```bash
uv run --frozen python -m app.database
```

A configured database should return `status: ready` and a `vector_version`. `not_configured` means `CCRI_DATABASE_URL` is unset. The check is read-only. The checked-in migrations define the backend-only `ccri` schema and pgvector extension; see [database setup and migrations](supabase/README.md) for local resets, hosted migration steps and database tests.

## Content preparation

1. Prepare text-based PDF, saved HTML or UTF-8 TXT files, up to **10 MiB** each. HTML/TXT sources need their original HTTP(S) URL; the extractor does not fetch webpages or perform OCR.
2. Record the source ID, title, category, owner, version/date, source location and review/publication status in the source register. Choose one canonical file per source/version. Label fictional material **demo** and leave unknown owners unassigned.
3. Set `CCRI_EXTRACTION_PREVIEW_ENABLED=true` in `backend/.env`, restart the local API and open [Source preview](http://localhost:3000/sources/preview). Inspect text order, page/URL citations, warnings and errors; download the JSON report if needed. The upload endpoint is for local development and is disabled by default.

Alternatively, try the checked-in synthetic HTML fixture from `backend/`:

```bash
uv run --frozen python -m app.extraction tests/fixtures/extraction/centre.html \
  --format html --source-key FIXTURE-001 --version 0.1 \
  --title "Synthetic centre" --mode demo \
  --source-uri https://ccri.example/overview \
  --output ../.private-extraction/fixture.json
```

Check the report's `status`; failures include an error code and recovery suggestion. Previews preserve document/version identity and citation locations but do **not** chunk, ingest, approve or publish content. Keep drafts unpublished until review and explicit publication are recorded. Keep private documents and reports outside Git; `.private-extraction/` is ignored. See [text extraction](backend/app/extraction/README.md) for supported inputs, limits and error handling.

## Checks

The [evaluation blueprint](evaluation/README.md) defines the development set and reserved-test structure. Actual reserved questions and references remain private.

From `backend/`:

```bash
uv run --frozen ruff check .
uv run --frozen pytest -q
```

From `frontend/`:

```bash
npm run lint
npm run typecheck
npm test
npm run build
npm run test:smoke
```

The smoke test starts both services and checks the frontend API helper, health and CORS. Stop existing services on ports 8000 and 3100 first. Use `npm start` to serve a production frontend build.

## Usage (planned)

Ask a question such as **“What documents do I need to apply for an internship?”**, then inspect the answer's citations. Unsupported questions will receive clarification or an available contact route.

## Roadmap

See the [prioritised backlog](https://github.com/shadrackbond/AI-RL-Chatbot/issues?q=is%3Aissue%20is%3Aopen) for acceptance criteria and dependencies.

- [x] Scaffold the frontend and backend.
- [x] Configure Supabase and database migrations.
- [x] Create fictional demo sources and the source register.
- [x] Add PDF and webpage text extraction previews.
- [ ] Add passage chunking and database ingestion.
- [ ] Add search, cited chat and source administration.
- [ ] Evaluate, deploy and publish the demo.

## License

[Apache License 2.0](LICENSE).
