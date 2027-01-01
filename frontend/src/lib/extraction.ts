import { apiBaseUrl } from "./api.ts";

export const MAX_FILE_BYTES = 10 * 1024 * 1024;
export type InputFormat = "pdf" | "html" | "text";
export type PreviewSource = {
  source_key: string;
  version_label: string;
  title: string;
  corpus_mode: "demo" | "institutional";
  source_uri: string | null;
};
export type TextUnit = {
  ordinal: number;
  text: string;
  citation_location: string;
  page_number: number | null;
  url: string | null;
  heading_path: string[];
  provenance: {
    source: PreviewSource;
    content_sha256: string;
    input_format: InputFormat;
  };
};
export type ExtractionReport = {
  schema_version: "2";
  extractor_revision: string;
  source: PreviewSource;
  input_format: string;
  content_sha256: string | null;
  status: "extracted" | "failed";
  publication_status: "unpublished";
  units: TextUnit[];
  warnings: string[];
  error: { code: string; message: string; page_number: number | null; suggestion?: string | null } | null;
};

export function inferInputFormat(filename: string): InputFormat | null {
  const suffix = filename.split(".").pop()?.toLowerCase();
  return suffix === "pdf" ? "pdf" : suffix === "html" || suffix === "htm" ? "html"
    : suffix === "txt" ? "text" : null;
}

export function validateExtractionFile(file: File): string | null {
  if (!file.size) return "This file is empty. Choose a non-empty PDF, HTML or TXT file.";
  if (file.size > MAX_FILE_BYTES) return "Choose a file no larger than 10 MiB.";
  if (!inferInputFormat(file.name)) return "This file type is unsupported. Export it as PDF, saved HTML or UTF-8 TXT first.";
  return null;
}

export function extractionFailureTitle(code: string): string {
  if (["EMPTY_INPUT", "EMPTY_DOCUMENT", "NO_EXTRACTABLE_TEXT"].includes(code)) return "No readable text found";
  if (code === "OCR_REQUIRED") return "This PDF needs OCR";
  if (code === "UNSUPPORTED_FORMAT") return "Unsupported file type";
  if (code === "ENCRYPTED_PDF") return "This PDF is locked";
  if (["MALFORMED_PDF", "MALFORMED_HTML", "MALFORMED_TEXT", "INVALID_ENCODING"].includes(code)) return "This file could not be read";
  return "Extraction needs attention";
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}
function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

export function parseExtractionReport(value: unknown): ExtractionReport {
  if (!record(value) || value.schema_version !== "2" || value.publication_status !== "unpublished" ||
      !["extracted", "failed"].includes(String(value.status)) ||
      typeof value.extractor_revision !== "string" || typeof value.input_format !== "string" ||
      !(value.content_sha256 === null || (typeof value.content_sha256 === "string" && /^[a-f0-9]{64}$/.test(value.content_sha256))) ||
      !record(value.source) || !strings(value.warnings) || !Array.isArray(value.units)) {
    throw new Error("Unexpected extraction response.");
  }
  const source = value.source;
  if (![source.source_key, source.version_label, source.title, source.source_uri].every(
    (field) => typeof field === "string",
  ) || !["demo", "institutional"].includes(String(source.corpus_mode))) {
    throw new Error("Unexpected extraction response.");
  }
  for (const [index, unit] of value.units.entries()) {
    if (!record(unit) || unit.ordinal !== index + 1 ||
        typeof unit.text !== "string" || typeof unit.citation_location !== "string" ||
        !strings(unit.heading_path) || !(unit.url === null || typeof unit.url === "string") ||
        !(unit.page_number === null || (Number.isInteger(unit.page_number) && Number(unit.page_number) > 0))) {
      throw new Error("Unexpected extraction response.");
    }
    const provenance = unit.provenance;
    if (!record(provenance) || !record(provenance.source) || value.content_sha256 === null ||
        provenance.content_sha256 !== value.content_sha256 || provenance.input_format !== value.input_format ||
        !["source_key", "version_label", "title", "corpus_mode", "source_uri"].every(
          (key) => (provenance.source as Record<string, unknown>)[key] === source[key],
        )) {
      throw new Error("Unexpected extraction provenance.");
    }
    const sourceUri = String(source.source_uri);
    if (value.input_format === "pdf") {
      const location = `${sourceUri.split("#")[0]}#page=${unit.page_number}`;
      const link = /^https?:/i.test(sourceUri) ? location : null;
      if (unit.page_number === null || unit.url !== link || unit.citation_location !== location) {
        throw new Error("Unexpected extraction provenance.");
      }
    } else if (unit.page_number !== null || !safeWebLink(unit.url as string | null) ||
        String(unit.url).split("#")[0] !== sourceUri.split("#")[0] ||
        (value.input_format === "text" && (unit.url !== sourceUri || unit.citation_location !== sourceUri))) {
      throw new Error("Unexpected extraction provenance.");
    }
  }
  if (value.status === "failed") {
    if (value.units.length || !record(value.error) || typeof value.error.code !== "string" ||
        !(value.error.suggestion === undefined || value.error.suggestion === null || typeof value.error.suggestion === "string") ||
        typeof value.error.message !== "string" || !(value.error.page_number === null ||
        (Number.isInteger(value.error.page_number) && Number(value.error.page_number) > 0))) {
      throw new Error("Unexpected extraction response.");
    }
  } else if (value.error !== null || value.units.length === 0) {
    throw new Error("Unexpected extraction response.");
  }
  return value as ExtractionReport;
}

export function safeWebLink(uri: string | null): string | null {
  if (!uri) return null;
  try {
    const url = new URL(uri);
    return ["https:", "http:"].includes(url.protocol) && !url.username && !url.password
      ? url.href : null;
  } catch { return null; }
}

export async function requestExtraction(
  file: File, inputFormat: InputFormat, source: PreviewSource, signal: AbortSignal,
): Promise<ExtractionReport> {
  const fileProblem = validateExtractionFile(file);
  if (fileProblem) throw new Error(fileProblem);
  const bytes = new Uint8Array(await file.arrayBuffer());
  signal.throwIfAborted();
  // Chunk conversion to avoid spreading a large file onto the JavaScript call stack.
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
  }
  const response = await fetch(`${apiBaseUrl}/extraction/preview`, {
    method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ source, input_format: inputFormat, file_base64: btoa(binary) }),
    cache: "no-store", credentials: "omit",
    signal: AbortSignal.any([signal, AbortSignal.timeout(30_000)]),
  });
  if (!response.ok) {
    let body: unknown;
    try { body = await response.json(); }
    catch { /* Older services and proxy errors may return text/HTML. */ }
    if (record(body) && record(body.detail) && typeof body.detail.message === "string" &&
        typeof body.detail.suggestion === "string" && body.detail.message.length <= 500 &&
        body.detail.suggestion.length <= 500) {
      throw new Error(`${body.detail.message} ${body.detail.suggestion}`);
    }
    const messages: Record<number, string> = {
      403: "Preview is only available from the local development service.",
      408: "The upload timed out. Check the connection and retry with a smaller file.",
      413: "This upload exceeds the 10 MiB file limit.",
      422: "Check the source details and original webpage URL, then try again.",
      429: "Another preview is running. Please try again shortly.",
      503: "The preview service is disabled. Enable the local preview service and try again.",
    };
    throw new Error(messages[response.status] ?? "Could not extract this file. Please try again.");
  }
  let body: unknown;
  try { body = await response.json(); }
  catch { throw new Error("The preview service returned an unreadable response. Retry the preview."); }
  try { return parseExtractionReport(body); }
  catch { throw new Error("The preview report is incompatible. Update and restart the frontend and backend together."); }
}
