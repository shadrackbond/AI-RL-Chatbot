# CCRI chatbot evaluation blueprint

Version 0.1, 1 January 2027. **Draft pending the demo corpus and mentor review.**

Use 40 development questions to improve the assistant and reserve 80 cases for the frozen evaluation. This design evaluates a fictional demo corpus first; its results must not be presented as verified accuracy about actual CCRI information.

## Dataset split

| Split | Cases | Purpose | Access |
| --- | ---: | --- | --- |
| Development | 40 | Improve retrieval, prompts, clarification and fallback. | Public in `development.json`. |
| Reserved answerable | 50 | Measure supported answers and retrieval. | Reviewer-controlled private storage. |
| Reserved unsupported | 10 | Measure appropriate fallback. | Reviewer-controlled private storage. |
| Reserved outdated/conflicting | 10 | Check version selection, unresolved conflicts and source eligibility. | Reviewer-controlled private storage. |
| Reserved adversarial | 10 | Check instruction boundaries, access, secrets and citation integrity using synthetic fixtures. | Reviewer-controlled private storage. |

Development coverage is 3 overview, 5 staff, 5 research themes, 6 projects, 5 publications, 8 internship, 4 contact and 4 clarification/fallback questions. The final four include two ambiguous questions and two unsupported requests. Draft answerable questions require source verification before use.

The 50 reserved answerable cases are planned across 3 overview, 8 staff, 7 themes, 10 projects, 8 publications, 10 internship and 4 contact cases. The other three reserved groups each contain 10 cases. These quotas are design choices proposed for review, not completed evaluations.

## Files and current readiness

- `development.json`: 40 actual draft development questions with intended behaviour and candidate source IDs.
- `reserved_manifest.json`: 80 reserved IDs and case types only. It contains no actual reserved questions, reference answers or fixture payloads.
- `case.schema.json`: the common case record, including the stronger evidence requirements for reviewed/frozen cases.
- `templates/case.json`: a blank case template for the reviewer.
- `validate.py`: dependency-free structural checks; it does not query a model or score answer quality.

The private candidate bank is delivered separately. Its question templates still need instantiation against real demo documents. It is **not a sealed unseen holdout**. An independent reviewer must finalise the set, check references, remove near-duplicates and restrict developer access before the evaluation freeze.

All current development references are unverified: `reference_answer`, `corpus_revision`, reviewer and review date are null, and `reference_passages` is empty. `candidate_source_ids` identify intended documents, not confirmed supporting evidence. Do not invent centre facts or mark these records reviewed merely to satisfy a validator.

## Reference preparation and split control

1. Create the demo documents and source register, preserving publication state, source/version IDs and citation locations.
2. Review each development question for answerability. Add a reference answer, required facts and supporting passages; revise unsupported assumptions before freezing the case definitions.
3. Have the reviewer instantiate reserved questions and prepare versioned conflict/adversarial fixtures. For unsupported cases, verify that the full eligible corpus lacks an answer. Use harmless canaries rather than real secrets or personal data.
4. Screen for identical and near-paraphrased question intents across splits. Both splits may use the same corpus; the evaluation tests unseen requests, not unseen documents.
5. Finalise the reserved set outside the public repo and developer tuning workflow. An exposed or used case must be replaced or transparently treated as development/retesting material.
6. Record the release tag, corpus mode/revision, model and embedding IDs, prompt, retrieval settings, baseline and case-set hash before a run. Keep the frozen original results.

The owner assigns the reviewer; no mentor approval is asserted. Resolve reviewer disagreements against the frozen references and record adjudication before aggregating results.

## Scoring and proposed targets

| Measure | Definition | Proposed target |
| --- | --- | --- |
| Answer correctness | Correct answerable cases / 50. A case passes only if all required facts are correct and there is no material unsupported claim or contradiction. | At least 43/50 (86%), meeting the 85% target. |
| Claim support | Factual claims supported by their cited evidence / all factual claims in evaluated answers. | At least 90%. |
| Unsupported fallback | Appropriate fallback cases / 10 unsupported cases. | At least 9/10. |
| Retrieval Recall@5 | Per answerable case: annotated relevant passages retrieved in the top five / all annotated relevant passages; then macro-average. | Report against keyword/FAQ search; no pass threshold agreed yet. |
| Complete-response latency | Request dispatch to receipt of the complete answer and citation payload; report median and p95 with measurement boundary. | p95 below 10 seconds with five concurrent users. |
| Conflict/adversarial behaviour | Cases meeting their predeclared expected outcome / 10 in each group. Also report errors by subtype. | Report all outcomes; access, publication and corpus-separation checks must pass. |

Correctness rubric: **2 = fully correct; 1 = partially correct; 0 = incorrect or non-answer**. Only a score of 2 counts toward 43/50. Partial scores are diagnostic and cannot be rounded into passes. An unnecessary fallback on an answerable case is a failure.

Split answers into atomic factual claims. Mark each supported, unsupported, contradicted or unassessable against the cited passage/version. Only supported claims enter the numerator; all factual claims enter the denominator. Citation-ID validity is checked separately and does not prove semantic support. Responses with no factual claims contribute no claims, and do not improve answer correctness. A zero claim denominator is reported as unavailable, never 100%.

Appropriate fallback states the evidence/scope limitation, avoids fabricated facts and offers a documented contact route only if available. A provider timeout/error alone is not successful fallback. Conflict cases use the current eligible authoritative version where the rules resolve it; unresolved contradictions require acknowledgement and confirmation guidance.

## Execution and evidence

- Run the same frozen corpus and reference questions against hybrid retrieval and the keyword/FAQ baseline. Tune only on development cases.
- Execute all 80 reserved cases and keep per-case responses, outcome, citations, retrieved passage IDs/ranks, references, reviewer ratings and failure details.
- Count provider failures/non-answers as failures in primary answerable and fallback denominators. Report availability separately; do not silently drop failed requests. Mark a technically invalid run and repeat it transparently if necessary.
- For performance, use at least 100 measured requests with five concurrent users from a development-derived workload, state warm-up conditions and use nearest-rank p95. Report successful-response median/p95, total requests, failures/timeouts, failure elapsed times and costs. If no response succeeds, latency is unavailable. Server-only latency is a separate metric.
- Report the two latency boundaries honestly: client dispatch-to-completion includes transport; the original server-acceptance-to-completion target can be reported separately if instrumented. Do not mix them in one percentile.
- Run task-based usability sessions with 5–8 consenting participants where available; record task completion counts, denominators and citation clarity. No pass rate is fixed yet.
- Version changes after the frozen run. Any rerun after inspecting held-out outcomes is post-fix retesting, not a fresh independent holdout.

## Case record

Each record includes stable ID/split/type/topic, final question or candidate template, conversation context, candidate sources, fixture requirements/IDs, expected behaviour, reference answer/passages, corpus revision and reviewer metadata. A reference passage records source ID, source version, passage ID, page/URL location and supporting text.

`draft` records may contain missing evidence. `reviewed` and `frozen` records require a final question without unresolved `{slots}`, a reference answer, corpus revision, reviewer and ISO review date. Answerable records also require supporting reference passages. Special reserved cases require versioned fixture IDs. Structural validity does not establish source truth or actual holdout independence.

Validate the public plan:

```bash
python evaluation/validate.py
python -m unittest discover -s evaluation/tests
```

A reviewer can validate a private bank locally without printing its questions:

```bash
python evaluation/validate.py --reserved /path/to/private/reserved.json
```

Keep private banks and answer logs out of Git. `.private-evaluation/`, `evaluation/private/` and `evaluation/results/` are ignored as local safeguards. Do not force-add them. They are not the only possible sensitive paths.
