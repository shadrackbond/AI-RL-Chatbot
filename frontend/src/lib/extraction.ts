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
};
export type ExtractionReport = {
  schema_version: "1";
  extractor_revision: string;
  source: PreviewSource;
  input_format: string;
  content_sha256: string | null;
  status: "extracted" | "failed";
  publication_status: "unpublished";
  units: TextUnit[];
  warnings: string[];
  error: { code: string; message: string; page_number: number | null } | null;
};

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}
function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

export function parseExtractionReport(value: unknown): ExtractionReport {
  if (!record(value) || value.schema_version !== "1" || value.publication_status !== "unpublished" ||
      !["extracted", "failed"].includes(String(value.status)) ||
      typeof value.extractor_revision !== "string" || typeof value.input_format !== "string" ||
      !(value.content_sha256 === null || typeof value.content_sha256 === "string") ||
      !record(value.source) || !strings(value.warnings) || !Array.isArray(value.units)) {
    throw new Error("Unexpected extraction response.");
  }
  const source = value.source;
  if (![source.source_key, source.version_label, source.title, source.source_uri].every(
    (field) => typeof field === "string",
  ) || !["demo", "institutional"].includes(String(source.corpus_mode))) {
    throw new Error("Unexpected extraction response.");
  }
  for (const unit of value.units) {
    if (!record(unit) || !Number.isInteger(unit.ordinal) || Number(unit.ordinal) < 1 ||
        typeof unit.text !== "string" || typeof unit.citation_location !== "string" ||
        !strings(unit.heading_path) || !(unit.url === null || typeof unit.url === "string") ||
        !(unit.page_number === null || (Number.isInteger(unit.page_number) && Number(unit.page_number) > 0))) {
      throw new Error("Unexpected extraction response.");
    }
  }
  if (value.status === "failed") {
    if (value.units.length || !record(value.error) || typeof value.error.code !== "string" ||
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
  if (file.size > MAX_FILE_BYTES) throw new Error("Choose a file no larger than 10 MiB.");
  if (!file.size) throw new Error("Choose a file containing text.");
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
    const messages: Record<number, string> = {
      403: "Preview is only available from the local development service.",
      413: "This upload exceeds the 10 MiB file limit.",
      422: "Check the source details and original webpage URL, then try again.",
      429: "Another preview is running. Please try again shortly.",
      503: "The preview service is disabled. Enable the local preview service and try again.",
    };
    throw new Error(messages[response.status] ?? "Could not extract this file. Please try again.");
  }
  return parseExtractionReport(await response.json());
}
