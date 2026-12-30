# AI-RL-Chatbot

An AI-powered research-centre information assistant developed as the CCRI internship practical project.

The proposed prototype helps visitors, prospective interns and researchers find information about staff, research themes, projects, publications, internship FAQs and contact routes. Answers should cite inspectable evidence and ask for clarification or fall back when the knowledge base cannot support an answer.

## Project status

**Planning and requirements stage — 30 December 2026.**

- Repository created.
- Target users, minimum scope, core journeys, information categories and proposed acceptance criteria drafted for mentor review.
- The initial corpus will use clearly labelled fictional demo documents.
- Application code, database migrations, ingestion, retrieval, chat and administration are not yet implemented in this repository.
- Requirements and evaluation targets are proposed; mentor approval and measured results are pending.

The detailed review document is maintained separately. This repository update contains only this README.

## Target users

| User group | Main need | Access |
| --- | --- | --- |
| Visitors | Understand the centre, its research areas and enquiry routes. | Public chat and published evidence. |
| Prospective interns | Find documented eligibility, application steps, required materials and dates. | Public information and links; application processing is outside scope. |
| Researchers | Locate relevant staff, projects, research themes and publications. | Public corpus only; no unpublished research access. |
| Administrators | Review, publish, replace and retire source material. | Authenticated administration with server-side authorisation. |

The first three groups are personas with the same public permissions. One administrator role is proposed for the prototype; a mentor review does not automatically grant application access.

## Minimum complete prototype

- English web chat with loading, failure and empty states.
- Keyword and semantic retrieval over eligible, published sources.
- Answers grounded in retrieved passages, with validated citations and inspectable evidence.
- Clarification for ambiguous questions and fallback for missing or unresolved conflicting evidence.
- Context isolated to the current user session.
- Controlled ingestion of text-based PDFs and HTML/webpage text, with extraction preview and parsing errors.
- Traceable source, version and passage records; repeat ingestion without duplicates.
- Authenticated source review, publication, replacement and archive, with an audit trail.
- Withdrawal of retired versions from fresh retrieval and relevant caches.
- Lightweight feedback, health checks, latency/error records and model-usage tracking.
- Responsive, keyboard-operable public and administration interfaces.

The minimum prototype is complete only when the public journeys and administrator lifecycle work together. These are intended capabilities, not features available today.

### Core journeys

| ID | Journey | Expected result |
| --- | --- | --- |
| J1 | Ask a supported question and inspect its citation. | The answer is supported by the cited source version and location. |
| J2 | Ask an ambiguous question and supply clarification. | The assistant asks a focused follow-up before asserting the missing information. |
| J3 | Ask about missing or conflicting information. | The assistant states the limitation and offers a documented contact route if available. |
| J4 | Import, review, publish, replace and archive a source. | An administrator can trace the changes; fresh answers exclude withdrawn versions. |

Historical citations must identify the version originally used and show its withdrawn status rather than silently substituting new evidence.

### Outside the minimum scope

- Internship submissions, admissions decisions, supervisor matching or eligibility guarantees.
- Executing research experiments, analysing private datasets or inventing scientific findings.
- Open-web browsing during chat or autonomous email, calendar and external-system actions.
- Multilingual/voice interfaces, native mobile apps, OCR for scanned PDFs and private researcher workspaces.

The assistant supplies information and contact links; it does not claim to send an enquiry or submit an application.

## Information categories

| Category | Intended content |
| --- | --- |
| Staff | Names, roles, research interests, affiliations and published contact routes. |
| Research themes | Theme descriptions and related staff/projects. |
| Projects | Summaries, leads, themes, status, dates and related outputs. |
| Publications | Titles, authors, years, venues, summaries and verified source links. |
| Internship FAQs | Documented eligibility, steps, materials, dates, duration, work format and enquiries. |
| Contact routes | Enquiry topics, responsible roles and published contact details. |

## Demo knowledge base

The initial development corpus will contain eight fictional documents:

1. Research Centre Overview.
2. Research Themes and Areas.
3. Staff and Researcher Directory.
4. Current Research Projects.
5. Publications Catalogue.
6. Internship Programme and Application Guide.
7. Frequently Asked Questions.
8. Contact and Enquiry Guide.

Every document and the demo interface must state:

> Fictional demonstration content — not official CCRI information.

Use consistent fictional identities, dates and cross-references, plus reserved example domains for sample contacts. These documents are planned and have not yet been added.

### Content controls

Each source should record a stable ID, title, category, owner, origin, version, date, ingestion status and review details. Each passage should retain its source/version ID and PDF page or webpage URL.

Track corpus mode (`demo` or `institutional`) separately from publication status (`draft`, `reviewed/approved`, `published`, `archived`). Public retrieval must enforce both publication eligibility and the selected mode.

Approval of a demo source authorises demonstration use only. Real institutional content requires an identified approving authority. Demo and institutional corpora must remain separate, and evaluation must state which corpus was used.

## Planned architecture

| Layer | Planned technology | Responsibility |
| --- | --- | --- |
| Frontend | Next.js and TypeScript | Public chat, evidence display and administration interface. |
| Backend | FastAPI | Authorisation, ingestion, retrieval and model orchestration. |
| Storage/search | PostgreSQL, pgvector and full-text search | Source/version records, passages, vectors and keyword retrieval. |
| Language model | Hosted Gemini through a server-side adapter | Generate answers from eligible retrieved evidence. |

Exact model identifiers, hosting, embedding model and API budget remain to be confirmed. Credentials stay on the server. Retrieved documents are evidence and must not override system instructions, grant permissions or trigger external actions.

## Proposed acceptance criteria

These are review targets, not measured results.

| Area | Proposed criterion |
| --- | --- |
| Answer correctness | At least 43 of 50 answerable held-out cases correct, meeting the 85% target; 43/50 is 86%. |
| Citation support | At least 90% of factual claims supported by their cited evidence, using explicit claim-level counts. |
| Unsupported questions | Appropriate fallback on at least 9 of 10 unsupported held-out cases. |
| Retrieval | Report Recall@5 and compare with a keyword/FAQ baseline on the same corpus; threshold pending mentor agreement. |
| Performance | Complete-response p95 below 10 seconds at five concurrent users, with median latency and failures reported. |
| Content controls | Pass designated authorisation, publication, retirement, citation-version and corpus-separation checks. |
| Reproducibility | A clean checkout installs and runs from the README once the application exists. |
| Handover | Prototype, source package, repository release, README, user/admin guide and demonstration refer to the same release. |

### Evaluation design

- Use 40 development questions for tuning.
- Reserve 80 held-out cases: 50 answerable, 10 unsupported, 10 outdated/conflicting and 10 adversarial.
- Keep held-out questions and references separate from development; arrange independent review before freezing the evaluation build.
- Freeze the release, corpus revision/mode, model and embedding IDs, prompt, retrieval configuration and baseline.
- Report conflict/adversarial outcomes separately, preserve errors and label post-fix runs as retesting.
- Propose at least 100 timed requests for the concurrency check; record environment, percentile method, failures and costs.
- Plan task-based usability sessions with 5–8 consenting participants where available.

Demo-corpus results validate demonstration behaviour. They do not establish accuracy about actual CCRI information.

## Development roadmap

1. Confirm the requirements and mentor decisions; create a prioritised implementation backlog.
2. Scaffold frontend/backend, local configuration, health endpoint and database migrations.
3. Create the demo documents and source register.
4. Implement extraction, traceable passages, repeatable ingestion and focused tests.
5. Build hybrid retrieval and the keyword/FAQ baseline.
6. Integrate cited chat, clarification, fallback and session isolation.
7. Complete administrator publication/versioning, reliability and feedback.
8. Evaluate, document, deploy and prepare the final handover.

## Running the project

There is no runnable application or dependency setup in this repository yet. Startup, migration, ingestion, test and deployment commands will be added and verified as each component is implemented.

## Final deliverables

- Deployed working prototype.
- Source code package.
- Versioned GitHub repository release.
- Detailed README with verified setup/run/test/deployment instructions.
- Illustrated visitor and administrator guide.
- A 3–5 minute demonstration video.

The existing plan targets final handover on **26 February 2027**; interim milestones should be reviewed against actual implementation progress.

## Mentor decisions pending

Confirm the minimum scope, content approval authority, acceptability of demo-only delivery, administrator workflow, evaluation rubric/targets, model/hosting budget, log retention and pilot arrangements.

## License

Apache License 2.0. See [LICENSE](LICENSE).
