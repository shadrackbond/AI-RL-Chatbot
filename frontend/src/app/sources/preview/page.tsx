import Link from "next/link";
import { ExtractionPreview } from "@/components/extraction-preview";

export const metadata = { title: "Extraction preview | CCRI Research Assistant" };

export default function PreviewPage() {
  return (
    <div className="mx-auto max-w-7xl px-5 py-8 sm:px-10">
      <a className="skip-link" href="#main-content">Skip to main content</a>
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-6">
        <Link href="/" className="font-semibold tracking-tight">CCRI / Research assistant</Link>
        <span className="rounded-full border border-teal-200 bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-900">Local development</span>
      </header>
      <main id="main-content" tabIndex={-1}>
        <div className="pb-8 pt-10">
          <p className="text-xs font-semibold uppercase tracking-widest text-teal-800">Source preparation</p>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">See what your source says.</h1>
          <p className="mt-4 max-w-2xl leading-7 text-slate-600">Inspect extracted text and citation locations before chunking or ingestion. Nothing is approved or published here.</p>
        </div>
        <ExtractionPreview />
      </main>
    </div>
  );
}
