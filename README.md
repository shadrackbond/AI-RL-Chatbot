# AI-RL-Chatbot

An AI assistant that helps visitors, prospective interns and researchers find research-centre information through answers backed by source citations.

**Status:** The frontend, backend and database foundation are set up. Offline PDF and webpage text extraction is available; database ingestion and cited chat are next.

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

`NEXT_PUBLIC_API_BASE_URL` selects the browser-visible API URL. `CCRI_CORS_ORIGINS` is a JSON list of allowed browser origins, defaulting to localhost/127.0.0.1 on port 3000. Invalid settings fail validation; restart the affected service after changes. No database or model credentials are needed. Keep Gemini keys and Supabase secret credentials server-side.

Health reports API process liveness, not database or model readiness.

For local Supabase, hosted migrations and the backend database check, see [database setup](supabase/README.md). Database credentials stay in the backend environment.

To preview PDF, saved HTML or copied webpage text, see [text extraction](backend/app/extraction/README.md). No database or model credentials are required.

For the browser preview, set `CCRI_EXTRACTION_PREVIEW_ENABLED=true` in `backend/.env`, restart the local API, then open [Source preview](http://localhost:3000/sources/preview). Upload a file to inspect its text, citation locations and warnings before ingestion.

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
