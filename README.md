# AI-RL-Chatbot

An AI assistant that helps visitors, prospective interns and researchers find research-centre information through answers backed by source citations.

**Status:** The frontend scaffold runs locally. Chat, the FastAPI backend and Supabase integration are coming next.

## Planned features

- Answer questions about staff, research themes, projects, publications and internships.
- Show source citations so users can verify answers.
- Ask for clarification or explain when information is unavailable.
- Let administrators upload, publish, update and archive sources.

Development will begin with fictional demo documents, clearly labelled as demonstration content.

## Tech stack

- **Frontend:** Next.js App Router, TypeScript, Tailwind CSS
- **Backend:** Python, FastAPI
- **Database and search:** Supabase (PostgreSQL), pgvector, full-text search
- **AI model:** Gemini

The backend, database and AI integrations are planned.

## Getting started

**Prerequisites:** Git and Node.js 22 or newer. Node.js 24 is recommended and recorded in `frontend/.nvmrc`.

Clone the repository:

```bash
git clone https://github.com/shadrackbond/AI-RL-Chatbot.git
cd AI-RL-Chatbot/frontend
npm ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). No environment variables or Supabase credentials are needed yet; `frontend/.env.example` records this boundary.

Run checks and a production build from `frontend/`:

```bash
npm run lint
npm run typecheck
npm run build
npm start
```

Frontend code lives in `frontend/src/app/`. Keep Gemini keys and Supabase secret/service credentials on the server.

## Usage (planned)

1. Open the chat and ask a question, such as **“What documents do I need to apply for an internship?”**
2. Read the answer and open its citations to check the supporting information.
3. If the sources cannot answer the question, receive clarification or guidance to an available contact route.

## Roadmap

See the [prioritised GitHub backlog](https://github.com/shadrackbond/AI-RL-Chatbot/issues?q=is%3Aissue%20is%3Aopen) for tasks, acceptance criteria and dependencies. P0 covers the foundation and core chatbot, P1 completes administration and reliability, and P2 covers final validation and handover.

- [x] Set up the Next.js and TypeScript frontend.
- [ ] Set up the FastAPI backend and Supabase database.
- [ ] Create demo sources and implement document ingestion.
- [ ] Add search, cited chat and source administration.
- [ ] Test, deploy and publish the demo.

## License

[Apache License 2.0](LICENSE).
