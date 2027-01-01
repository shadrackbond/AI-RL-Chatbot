"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { extractionFailureTitle, inferInputFormat, requestExtraction, safeWebLink, validateExtractionFile } from "@/lib/extraction";
import type { ExtractionReport, InputFormat } from "@/lib/extraction";

const field = "mt-2 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm";
const label = "block text-sm font-medium text-slate-700";

export function ExtractionPreview() {
  const [file, setFile] = useState<File | null>(null);
  const [format, setFormat] = useState<InputFormat>("pdf");
  const [sourceKey, setSourceKey] = useState("");
  const [version, setVersion] = useState("0.1");
  const [title, setTitle] = useState("");
  const [mode, setMode] = useState<"demo" | "institutional">("demo");
  const [uri, setUri] = useState("");
  const [report, setReport] = useState<ExtractionReport | null>(null);
  const [selected, setSelected] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const active = useRef<AbortController | null>(null);
  const sequence = useRef(0);
  useEffect(() => () => { active.current?.abort(); }, []);

  function invalidate() {
    sequence.current++;
    active.current?.abort();
    setReport(null); setError(null); setLoading(false); setSelected(0);
  }

  function chooseFile(next: File | null) {
    invalidate(); setFile(next);
    if (!next) return;
    const inferred = inferInputFormat(next.name);
    if (inferred) setFormat(inferred);
    setTitle(next.name.replace(/\.[^.]+$/, "").replaceAll("_", " ").slice(0, 256));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    invalidate();
    const current = ++sequence.current;
    const controller = new AbortController(); active.current = controller;
    setLoading(true);
    try {
      const result = await requestExtraction(file, format, {
        source_key: sourceKey.trim(), version_label: version.trim(), title: title.trim(),
        corpus_mode: mode, source_uri: uri.trim() || null,
      }, controller.signal);
      if (sequence.current === current) setReport(result);
    } catch (cause) {
      if (sequence.current === current && !controller.signal.aborted) {
        setError(cause instanceof Error && cause.name === "TimeoutError"
          ? "The preview timed out. Try a smaller file or retry."
          : cause instanceof Error && cause.name === "NotReadableError"
          ? "The selected file could not be read. Choose it again or export a fresh copy."
          : cause instanceof Error && cause.name !== "TypeError" ? cause.message
          : "Cannot reach the preview service. Check the connection and try again.");
      }
    } finally {
      if (sequence.current === current) setLoading(false);
    }
  }

  function download() {
    if (!report) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }));
    const link = document.createElement("a"); link.href = url;
    link.download = "extraction-preview.json"; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const unit = report?.units[selected];
  const citationLink = safeWebLink(unit?.url ?? null);
  const fileProblem = file ? validateExtractionFile(file) : null;
  return (
    <div className="grid items-start gap-6 pb-16 lg:grid-cols-[340px_minmax(0,1fr)]">
      <form onSubmit={submit} className="rounded-2xl border border-slate-200 bg-white p-6">
        <h2 className="text-lg font-semibold">Choose a source</h2>
        <p className="mt-2 text-sm leading-6 text-slate-600">PDF, saved HTML or copied webpage text. Up to 10 MiB. Web addresses are used for citations only.</p>
        <label className={`${label} mt-6`} htmlFor="source-file">Source file</label>
        <input id="source-file" type="file" required accept=".pdf,.html,.htm,.txt,application/pdf,text/html,text/plain"
          className="mt-2 block w-full min-w-0 text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-teal-50 file:px-3 file:py-2 file:font-medium file:text-teal-900"
          onChange={(e) => chooseFile(e.target.files?.[0] ?? null)} />
        <label className={`${label} mt-5`} htmlFor="source-format">Input format</label>
        <select id="source-format" className={field} value={format} onChange={(e) => { invalidate(); setFormat(e.target.value as InputFormat); }}>
          <option value="pdf">PDF</option><option value="html">Saved HTML page</option><option value="text">Copied webpage text</option>
        </select>
        <div className="mt-5 grid grid-cols-[minmax(0,1fr)_90px] gap-3">
          <label className={label}>Source ID<input className={field} value={sourceKey} required maxLength={256} placeholder="DEMO-001" onChange={(e) => { invalidate(); setSourceKey(e.target.value); }} /></label>
          <label className={label}>Version<input className={field} value={version} required maxLength={256} onChange={(e) => { invalidate(); setVersion(e.target.value); }} /></label>
        </div>
        <label className={`${label} mt-5`}>Document title<input className={field} required value={title} maxLength={256} onChange={(e) => { invalidate(); setTitle(e.target.value); }} /></label>
        <label className={`${label} mt-5`}>Corpus<select className={field} value={mode} onChange={(e) => { invalidate(); setMode(e.target.value as "demo" | "institutional"); }}>
          <option value="demo">Fictional demonstration</option><option value="institutional">Institutional</option>
        </select></label>
        <label className={`${label} mt-5`}>Original source URL{format === "pdf" && <span className="font-normal text-slate-500"> (optional)</span>}
          <input className={field} type="url" required={format !== "pdf"} value={uri} placeholder="https://…" onChange={(e) => { invalidate(); setUri(e.target.value); }} />
        </label>
        {format === "pdf" && <p className="mt-2 text-xs leading-5 text-slate-500">A PDF without a URL receives a content fingerprint reference.</p>}
        <div className="mt-6 flex gap-3">
          <button type="submit" disabled={!file || !!fileProblem || loading}
            className="flex-1 rounded-xl bg-teal-900 px-4 py-3 text-sm font-semibold text-white hover:bg-teal-800 disabled:cursor-not-allowed disabled:opacity-50">
            {loading ? "Extracting…" : "Preview extraction"}
          </button>
          {loading && <button type="button" onClick={invalidate} className="rounded-xl border border-slate-300 px-3 text-sm">Cancel</button>}
        </div>
      </form>
      <section aria-label="Extraction preview" aria-busy={loading} className="min-w-0 rounded-2xl border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-6 py-5">
          <h2 className="font-semibold">Extraction preview</h2>
          {report && <button onClick={download} className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold hover:bg-slate-50">Download JSON</button>}
        </div>
        <p role="status" className="sr-only">{loading ? "Extracting source text." : report ? (report.status === "extracted" ? `Preview ready: ${report.units.length} text units.` : "Extraction failed.") : "Ready to preview a source."}</p>
        {(error || fileProblem) && <div role="alert" className="m-6 rounded-xl border border-red-200 bg-red-50 p-4 text-sm leading-6 text-red-900">{error || fileProblem}</div>}
        {report ? <div className="p-6">
          <div className="flex flex-wrap items-center gap-2 text-xs font-medium">
            <span className="rounded-md bg-slate-100 px-2 py-1">{report.source.source_key} · v{report.source.version_label}</span>
            <span className="rounded-md bg-sky-50 px-2 py-1 text-sky-900">{report.source.corpus_mode === "demo" ? "Fictional demonstration" : "Institutional draft"}</span>
            <span className="rounded-md bg-amber-50 px-2 py-1 text-amber-900">Unpublished</span>
          </div>
          <h3 className="mt-4 text-xl font-semibold">{report.source.title}</h3>
          {report.error ? <div role="alert" className="mt-5 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
            <p className="font-semibold">{extractionFailureTitle(report.error.code)}</p><p className="mt-2 leading-6">{report.error.message}</p>
            <p className="mt-3 leading-6"><span className="font-semibold">What to do next: </span>{report.error.suggestion || "Choose a fresh copy of the source and try again."}</p>
            <p className="mt-2 font-mono text-xs">{report.error.code}{report.error.page_number && ` · Page ${report.error.page_number}`}</p>
          </div> : <>
            <p className="mt-2 text-sm text-slate-500">{report.units.length} {report.input_format === "pdf" ? "text pages" : "text sections"} · {report.units.reduce((sum, part) => sum + part.text.length, 0).toLocaleString()} characters</p>
            <label className={`${label} mt-6`}>{report.input_format === "pdf" ? "Page" : "Section"}
              <select aria-label={report.input_format === "pdf" ? "Page" : "Section"} className={field} value={selected} onChange={(e) => setSelected(Number(e.target.value))}>
                {report.units.map((part, index) => <option key={part.ordinal} value={index}>{part.page_number ? `Page ${part.page_number}` : `${part.ordinal}. ${part.heading_path.join(" / ") || "Introduction"}`}</option>)}
              </select>
            </label>
            {unit && <>
              <p className="mt-4 break-all text-xs leading-5 text-slate-500">{citationLink ? <a href={citationLink} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">{unit.citation_location}</a> : unit.citation_location}</p>
              <pre data-testid="extracted-text" className="mt-4 max-h-[560px] overflow-auto whitespace-pre-wrap break-words rounded-xl border border-slate-200 bg-slate-50 p-5 font-sans text-sm leading-7 text-slate-800">{unit.text}</pre>
            </>}
          </>}
          {!!report.warnings.length && <aside className="mt-5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm leading-6 text-amber-950" aria-label="Extraction warnings"><p className="font-semibold">Review notes</p><ul className="mt-2 list-disc space-y-1 pl-5">{report.warnings.map((warning, i) => <li key={i}>{warning}</li>)}</ul></aside>}
          <details className="mt-5 text-xs text-slate-500"><summary className="cursor-pointer py-2">Source fingerprint</summary><p className="break-all font-mono leading-6">{report.content_sha256 ?? "Unavailable"}</p></details>
          <p className="mt-5 border-t border-slate-200 pt-4 text-xs leading-6 text-slate-500">Preview only. Nothing has been ingested, approved or published.</p>
        </div> : <div className="grid min-h-[420px] place-items-center p-8 text-center">
          <div className="max-w-sm"><span aria-hidden="true" className="mx-auto grid size-14 place-items-center rounded-2xl bg-teal-50 text-2xl text-teal-900">≡</span>
            <h3 className="mt-5 text-lg font-semibold">{loading ? "Reading your source…" : "Your text will appear here"}</h3>
            <p className="mt-3 text-sm leading-7 text-slate-500">{loading ? "Extracting text and preserving its citation locations." : "Choose a file and preview it to inspect reading order, page references and any extraction warnings."}</p>
          </div>
        </div>}
      </section>
    </div>
  );
}
