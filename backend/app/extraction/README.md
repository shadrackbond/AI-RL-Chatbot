# Text extraction

CCRI-04 provides previews for text-based PDFs, saved HTML pages and copied webpage text through the CLI and a local browser screen. It does not fetch URLs, run JavaScript, call a model or write to Supabase. The original source URL is citation metadata only.

## Browser preview

Set `CCRI_EXTRACTION_PREVIEW_ENABLED=true` in `backend/.env`, restart FastAPI bound to `127.0.0.1`, and start the frontend normally. Open `http://localhost:3000/sources/preview` or use **Source preview** in the home navigation. Choose a file, check its source ID/version/title and corpus mode, then select **Preview extraction**. Browse PDF pages or HTML sections, inspect citations and warnings, and optionally download the JSON report. Source edits clear old results; cancellation and superseded requests cannot replace the current preview.

The browser sends uploaded bytes in a bounded JSON request to `POST /extraction/preview`. Files and reports are not stored by the API. A PDF without an original URL receives a `urn:ccri-upload:sha256:<fingerprint>` reference, not an invented source URL. Webpage inputs require their original HTTP(S) URL. Extracted text is displayed as escaped plain text.

This endpoint is **disabled by default** and accepts only loopback clients, a loopback request hostname and an explicitly allowed browser origin. Keep it disabled on public deployments until administrator authentication is available. It allows one active upload/extraction per API process, enforces a 14 MiB encoded request limit and a 10 MiB decoded file limit, and returns `Cache-Control: no-store`. No browser credentials or model keys are needed. Cancelling in the browser discards the result; an already-started parser may continue until its bounded timeout.

## CLI preview

From `backend/`, run `uv sync --frozen`. Use a local file path and the source register's stable ID, version and corpus mode:

```bash
uv run --frozen python -m app.extraction /path/to/document.pdf \
  --format pdf --source-key DEMO-001 --version 0.1 \
  --title "Research Centre Overview" --mode demo \
  --output ../.private-extraction/DEMO-001.json
```

PDFs use the absolute local file URI unless `--source-uri https://...` is supplied. Each text unit retains its original one-based page number and a `#page=N` citation location, including when a blank page is omitted.

For HTML, save the page locally and supply its original URL. This command uses a small, synthetic fixture; the reserved `.example` URL is never requested:

```bash
uv run --frozen python -m app.extraction tests/fixtures/extraction/centre.html \
  --format html --source-key FIXTURE-001 --version 0.1 \
  --title "Synthetic centre" --mode demo \
  --source-uri https://ccri.example/overview \
  --output ../.private-extraction/fixture.json
```

For copied webpage text, save a UTF-8 `.txt` file and use `--format text` with its original HTTP(S) URL. HTML also requires UTF-8. PDF file extensions do not override the explicit format or PDF-header validation.

The command writes a JSON report on both extraction success and parsing failure. Exit status is `0` for extracted, `1` for a recorded extraction failure and `2` for invalid command arguments or inability to save the report. Existing reports at the specified output path are atomically replaced; the source input cannot be the output path. Reports are private files (mode `0600` on POSIX) and should remain outside Git. Standard output contains status, unit count, error code and safe error/recovery messages; it never includes source text or parser tracebacks.

## Preview contract

Reports contain `schema_version`, `extractor_revision`, `source`, the raw input's `content_sha256`, `input_format`, `status`, `publication_status`, `units`, `warnings` and `error`. Unreadable or oversized files have no complete fingerprint and use `null`. Source identity includes `source_key`, `version_label`, `title`, `corpus_mode` and `source_uri`.

**Schema 2 / `ccri-extraction-3`:** every text unit also carries `provenance`, containing the complete `source` identity, `content_sha256` and `input_format`. A detached unit therefore retains its document identity alongside its own `page_number`, `url`, heading path and citation location. Corpus mode plus source key identifies the registered source; version label and fingerprint identify the exact extracted revision. These are register identities, not invented database UUIDs. Failed reports have no units.

Reports reject units from a different source, version, corpus mode, file fingerprint or input format. PDF units require positive physical page numbers, preserved even when blank pages are omitted; their HTTP(S) URLs include `#page=N`. Local-file and uploaded-content references stay non-clickable. Webpage URLs retain their query strings, HTML uses only actual unique anchors, and copied webpage text retains the original fragment too. HTML canonical/base tags cannot replace the user-supplied source URL.

Future chunking must copy the parent unit's provenance and location into every resulting passage rather than reconstruct citation identity from its text or preview ordinal. Schema 1 exports lack per-unit provenance and must be re-extracted for this contract. Update/restart the frontend and backend together when switching to schema 2; this change does not add ingestion or database writes.

Each unit contains its ordinal, plain text and `citation_location`. PDF units include `page_number`. HTML units include a heading path and URL, with an anchor only when that ID actually exists and is unique. Sections without an anchor retain the page URL plus a section ordinal/heading label. Copied text retains the original URL. Ordinals are preview locations, not database passage IDs; paragraph chunking, idempotent storage and retries belong to CCRI-05.

Every report remains `unpublished`. `extracted` means a preview is available, not that database processing is `ready`, content is approved, or a source may be published. Failed reports contain a stable error code and no partial units. The existing database constraint also rejects publication when `processing_status = 'failed'`, even with approval evidence. This command records errors in JSON; database ingestion-run recording is a separate step.

## Parsing and limits

- PDFs use pinned pypdf in strict mode. Original page order is retained. OCR, encrypted PDFs and automatic repair of malformed PDFs are unsupported. Image/graphics pages without text fail with `OCR_REQUIRED`; wholly blank PDFs fail with `NO_EXTRACTABLE_TEXT`. Blank pages inside text documents produce warnings. Mixed text/image pages may have incomplete image text and need human preview review. Multi-column reading order and tables also need review.
- HTML uses pinned Beautiful Soup with Python's `html.parser`. It preserves headings, block order, lists and inline text. Scripts, templates, embedded objects, navigation/footer boilerplate, form controls and explicitly hidden subtrees are removed. Comments are excluded. Common missing closing tags are tolerated; non-HTML text, XML/entity declarations and invalid encodings fail. External stylesheets and JavaScript are not rendered. Extracted content is untrusted **plain text**: any future UI must escape it rather than render it as HTML.
- Limits: 10 MiB input, 100 PDF pages, 10 MiB decoded content stream per PDF page, 1,000,000 extracted characters and 1,000 HTML sections. Limits fail rather than truncate. A separate worker has a 20-second wall-clock timeout. On systems supporting `resource`, it also has 15 CPU seconds and a 512 MiB address-space ceiling. Worker failures are reported explicitly; there is no new public upload endpoint.

Common error codes: `EMPTY_INPUT`, `EMPTY_DOCUMENT`, `MALFORMED_PDF`, `ENCRYPTED_PDF`, `OCR_REQUIRED`, `NO_EXTRACTABLE_TEXT`, `MALFORMED_HTML`, `MALFORMED_TEXT`, `UNSUPPORTED_FORMAT`, `UNSUPPORTED_MARKUP`, `INVALID_ENCODING`, `URL_REQUIRED`, `INPUT_UNAVAILABLE`, `LIMIT_EXCEEDED`, `RESOURCE_LIMIT`, `EXTRACTION_TIMEOUT` and `WORKER_FAILED`.

## Errors and recovery

Every recorded extraction error has a stable `code`, a safe `message`, an optional PDF `page_number`, and a `suggestion` explaining the next step. The preview shows this guidance, and failed JSON downloads retain it. This is an additive schema 2 field; extractor revision 3 identifies the stricter file/content checks.

| Problem | Result | Next step |
| --- | --- | --- |
| Empty, whitespace-only or invisible-only text | `EMPTY_INPUT` / `EMPTY_DOCUMENT` | Choose a source containing visible text. |
| PDF with no usable text | `NO_EXTRACTABLE_TEXT` / `OCR_REQUIRED` | Use a text-based copy or run OCR first. |
| Word, image or archive input | `UNSUPPORTED_FORMAT` | Export PDF, saved HTML or UTF-8 TXT. |
| PDF declared as webpage text | `FORMAT_MISMATCH` | Select the PDF input format. |
| Damaged PDF or unusable HTML | `MALFORMED_PDF` / `MALFORMED_HTML` | Re-export the original document or page. |
| Locked PDF | `ENCRYPTED_PDF` | Ask the owner for an unlocked, text-based copy. |
| Invalid text encoding | `INVALID_ENCODING` | Save the source as UTF-8. |
| Size, memory or time limit | `LIMIT_EXCEEDED` / `RESOURCE_LIMIT` / `EXTRACTION_TIMEOUT` | Try a smaller source file. |

The browser accepts `.pdf`, `.html`, `.htm` and `.txt`; unsupported extensions and empty files are blocked before upload, including after metadata edits. The backend independently detects common unsupported binary signatures, so a renamed document is not silently read as text. Binary detection supplements format validation; it is not a complete file-identification service.

Parsing failures return HTTP 200 with a **failed preview report**, not a successful extraction. Unsupported declared formats also produce an inspectable failed report. Invalid requests, source details, uploads, local-access restrictions or service availability use HTTP 4xx/5xx with `detail: {code, message, suggestion}`. Clients must inspect `report.status`, not just the HTTP status. Failed reports have no partial text units and remain unpublished; no automatic ingestion or publication follows a retry.

## Tests

```bash
uv run --frozen ruff check .
uv run --frozen pytest -q
```

Tests create small synthetic PDFs and use the checked-in HTML fixture. They cover page/heading citations, text order, Unicode, active/hidden markup removal, malformed/scanned/encrypted/empty inputs, resource failures, CLI error recording and private report permissions. No reserved test questions or private demo documents are committed. The database suite includes a failed-extraction publication check.

Browser tests run against both local services using synthetic inputs. After a frontend build, run from `frontend/`:

```bash
npx playwright install chromium
npm run test:e2e
```

Ports 8000 and 3100 must be free. On Linux with a preinstalled Chromium binary, `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` can select it. The test runner enables the local preview endpoint only for its test process. Browser screenshots and traces are ignored by Git and can contain source text; do not commit private uploads or test artifacts.
