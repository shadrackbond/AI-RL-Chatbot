import assert from "node:assert/strict";
import { afterEach, mock, test } from "node:test";
import { inferInputFormat, parseExtractionReport, requestExtraction, safeWebLink, validateExtractionFile } from "../src/lib/extraction.ts";

afterEach(() => mock.restoreAll());
const source = { source_key: "FIXTURE-001", version_label: "0.1", title: "Fixture", corpus_mode: "demo", source_uri: "https://ccri.example/source" };
const report = {
  schema_version: "2", extractor_revision: "ccri-extraction-3", source, input_format: "html",
  content_sha256: "a".repeat(64), status: "extracted", publication_status: "unpublished",
  units: [{ ordinal: 1, text: "<script>not executed</script>", citation_location: source.source_uri, page_number: null, url: source.source_uri, heading_path: [], provenance: { source, input_format: "html", content_sha256: "a".repeat(64) } }], warnings: [], error: null,
};

test("accepts previews and recorded extraction failures", () => {
  assert.deepEqual(parseExtractionReport(report), report);
  assert.equal(parseExtractionReport({ ...report, status: "failed", units: [], error: { code: "EMPTY_INPUT", message: "Empty input", page_number: null } }).status, "failed");
});

test("rejects malformed contracts and failures with partial text", () => {
  for (const change of [{ schema_version: "1" }, { publication_status: "published" }, { source: {} }, { units: [{}] }, { units: [] }, { warnings: [1] }, { status: "failed" }]) {
    assert.throws(() => parseExtractionReport({ ...report, ...change }), /Unexpected extraction response/);
  }
});

test("rejects detached units with missing or mismatched document provenance", () => {
  const unit = report.units[0];
  for (const provenance of [undefined, { ...unit.provenance, content_sha256: "b".repeat(64) },
    { ...unit.provenance, source: { ...source, version_label: "0.2" } },
    { ...unit.provenance, source: { ...source, source_key: "ANOTHER-SOURCE" } },
    { ...unit.provenance, source: { ...source, corpus_mode: "institutional" } }]) {
    assert.throws(() => parseExtractionReport({ ...report, units: [{ ...unit, provenance }] }), /Unexpected extraction provenance/);
  }
});

test("validates PDF page locations and retains complete copied-text URLs", () => {
  const unit = report.units[0];
  const pdfUnit = { ...unit, page_number: 3, url: source.source_uri + "#page=3",
    citation_location: source.source_uri + "#page=3", provenance: { ...unit.provenance, input_format: "pdf" } };
  assert.equal(parseExtractionReport({ ...report, input_format: "pdf", units: [pdfUnit] }).units[0].page_number, 3);
  assert.throws(() => parseExtractionReport({ ...report, input_format: "pdf", units: [{ ...pdfUnit, page_number: 0 }] }));
  const anchored = { ...source, source_uri: source.source_uri + "?lang=en#apply" };
  const textUnit = { ...unit, url: anchored.source_uri, citation_location: anchored.source_uri,
    provenance: { ...unit.provenance, source: anchored, input_format: "text" } };
  assert.equal(parseExtractionReport({ ...report, source: anchored, input_format: "text", units: [textUnit] }).units[0].url, anchored.source_uri);
  assert.throws(() => parseExtractionReport({ ...report, units: [{ ...unit, url: "https://other.example" }] }));
});

test("citation links permit only HTTP(S) without embedded credentials", () => {
  assert.equal(safeWebLink("https://ccri.example/x#section"), "https://ccri.example/x#section");
  for (const uri of [null, "javascript:alert(1)", "file:///tmp/local.pdf", "urn:ccri-upload:sha256:a", "https://user:pass@ccri.example/"]) {
    assert.equal(safeWebLink(uri), null);
  }
});

test("uploads binary bytes faithfully without cookies or caching", async () => {
  const fetched = mock.method(globalThis, "fetch", async () => Response.json(report));
  const bytes = new Uint8Array([0, 127, 128, 255]);
  await requestExtraction(new File([bytes], "fixture.pdf"), "pdf", source, new AbortController().signal);
  const [url, options] = fetched.mock.calls[0].arguments;
  assert.ok(url.endsWith("/extraction/preview"));
  assert.equal(options.credentials, "omit"); assert.equal(options.cache, "no-store");
  assert.deepEqual(Buffer.from(JSON.parse(options.body).file_base64, "base64"), Buffer.from(bytes));
});

test("rejects empty, oversized and cancelled uploads before sending", async () => {
  const fetched = mock.method(globalThis, "fetch", () => { throw new Error("must not fetch"); });
  const controller = new AbortController(); controller.abort();
  await assert.rejects(requestExtraction(new File([], "empty.txt"), "text", source, controller.signal), /empty/);
  await assert.rejects(requestExtraction(new File([new Uint8Array(10 * 1024 * 1024 + 1)], "large"), "pdf", source, controller.signal), /10 MiB/);
  await assert.rejects(requestExtraction(new File(["text"], "file.txt"), "text", source, controller.signal), { name: "AbortError" });
  assert.equal(fetched.mock.calls.length, 0);
});

test("reports unavailable preview service", async () => {
  mock.method(globalThis, "fetch", async () => new Response("disabled", { status: 503 }));
  await assert.rejects(requestExtraction(new File(["text"], "file.txt"), "text", source, new AbortController().signal), /disabled/);
});

test("recognises supported suffixes and blocks unsupported uploads before sending", async () => {
  assert.equal(inferInputFormat("Guide.PDF"), "pdf");
  assert.equal(inferInputFormat("guide.htm"), "html");
  assert.equal(inferInputFormat("copied.txt"), "text");
  const fetched = mock.method(globalThis, "fetch", () => { throw new Error("must not fetch"); });
  for (const name of ["document.docx", "archive.zip", "photo.png", "extensionless"]) {
    const file = new File(["synthetic"], name);
    assert.equal(inferInputFormat(name), null);
    assert.match(validateExtractionFile(file), /unsupported/);
    await assert.rejects(requestExtraction(file, "text", source, new AbortController().signal), /Export/);
  }
  assert.equal(fetched.mock.calls.length, 0);
});

test("uses structured API recovery guidance for request errors", async () => {
  mock.method(globalThis, "fetch", async () => Response.json({ detail: {
    code: "URL_REQUIRED", message: "Original URL is missing.", suggestion: "Enter the original HTTP(S) webpage URL.",
  } }, { status: 422 }));
  await assert.rejects(requestExtraction(new File(["text"], "file.txt"), "text", source, new AbortController().signal), /Original URL is missing.*Enter the original HTTP/);
});

test("turns malformed service responses into safe recovery messages", async () => {
  mock.method(globalThis, "fetch", async () => new Response("<html>proxy failed</html>"));
  await assert.rejects(requestExtraction(new File(["text"], "file.txt"), "text", source, new AbortController().signal), /unreadable response.*Retry/);
});
