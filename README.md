# AI-RL-Chatbot

An AI assistant that helps visitors, prospective interns and researchers find research-centre information through answers backed by source citations.

**Status:** Planning stage. Application code, screenshots and a live demo are not available yet.

## Planned features

- Answer questions about staff, research themes, projects, publications and internships.
- Show source citations so users can verify answers.
- Ask for clarification or explain when information is unavailable.
- Let administrators upload, publish, update and archive sources.

Development will begin with fictional demo documents, clearly labelled as demonstration content.

## Tech stack

- **Frontend:** Next.js, TypeScript
- **Backend:** Python, FastAPI
- **Database and search:** Supabase (PostgreSQL), pgvector, full-text search
- **AI model:** Gemini

These technologies are planned; the application has not been scaffolded yet.

## Getting started

**Prerequisite:** Git.

Clone the repository:

```bash
git clone https://github.com/shadrackbond/AI-RL-Chatbot.git
cd AI-RL-Chatbot
```

There is no runnable application yet. Required runtime versions, dependency installation, environment variables and startup commands will be added when the frontend and backend are implemented.

## Usage (planned)

1. Open the chat and ask a question, such as **“What documents do I need to apply for an internship?”**
2. Read the answer and open its citations to check the supporting information.
3. If the sources cannot answer the question, receive clarification or guidance to an available contact route.

## Roadmap

See the [prioritised GitHub backlog](https://github.com/shadrackbond/AI-RL-Chatbot/issues?q=is%3Aissue%20is%3Aopen) for tasks, acceptance criteria and dependencies. P0 covers the foundation and core chatbot, P1 completes administration and reliability, and P2 covers final validation and handover.

- [ ] Set up the frontend, backend and database.
- [ ] Create demo sources and implement document ingestion.
- [ ] Add search, cited chat and source administration.
- [ ] Test, deploy and publish the demo.

## License

[Apache License 2.0](LICENSE).
