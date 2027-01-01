import Link from "next/link";

import { BackendStatus } from "@/components/backend-status";

const categories = [
  { title: "People", description: "Find staff roles, research interests and contact routes." },
  { title: "Research themes", description: "Explore the questions and ideas behind the research." },
  { title: "Projects", description: "Discover research projects, their focus and related work." },
  { title: "Publications", description: "Find papers and follow the sources behind the findings." },
  { title: "Internships", description: "Understand application steps and frequently asked questions." },
  { title: "Contact routes", description: "Find the right place to direct your enquiry." },
];

export default function Home() {
  return (
    <>
      <a className="skip-link" href="#main-content">Skip to main content</a>
      <div className="mx-auto max-w-6xl px-6 sm:px-10">
        <header className="flex flex-wrap items-center justify-between gap-5 border-b border-slate-200 py-6">
          <Link href="/" className="flex items-center gap-3 font-semibold tracking-tight" aria-label="CCRI Research Assistant home">
            <span className="grid size-10 place-items-center rounded-xl bg-teal-900 text-white" aria-hidden="true">C</span>
            <span>CCRI <span className="font-normal text-slate-600">/ Research assistant</span></span>
          </Link>
          <nav aria-label="Main navigation" className="flex gap-6 text-sm font-medium">
            <Link href="/sources/preview" className="hover:text-teal-800">Source preview</Link>
            <a href="#explore" className="hover:text-teal-800">Explore</a>
            <a href="https://github.com/shadrackbond/AI-RL-Chatbot" className="hover:text-teal-800">View project <span aria-hidden="true">↗</span></a>
          </nav>
        </header>
        <main id="main-content" tabIndex={-1}>
          <section className="py-16 sm:py-24" aria-labelledby="welcome-heading">
            <p className="mb-7 inline-flex rounded-full border border-teal-200 bg-teal-50 px-3 py-1 text-xs font-semibold uppercase tracking-widest text-teal-900">Prototype in development</p>
            <h1 id="welcome-heading" className="max-w-3xl text-4xl font-semibold leading-tight tracking-tight sm:text-6xl">
              Research information,<br /><span className="text-teal-800">within reach.</span>
            </h1>
            <p className="mt-6 max-w-2xl text-lg leading-8 text-slate-600">
              A clearer way to find information about people, research and opportunities.
              The assistant will bring answers and their supporting sources together in one place.
            </p>
            <a href="#explore" className="mt-8 inline-flex rounded-xl bg-teal-900 px-5 py-3 text-sm font-semibold text-white hover:bg-teal-800">
              Explore what&apos;s coming <span className="ml-3" aria-hidden="true">↓</span>
            </a>
          </section>
          <section id="explore" aria-labelledby="explore-heading" className="scroll-mt-8 pb-16">
            <p className="text-xs font-semibold uppercase tracking-widest text-teal-800">The knowledge base</p>
            <h2 id="explore-heading" className="mt-3 text-2xl font-semibold tracking-tight">One starting point. Six areas to explore.</h2>
            <ul className="mt-7 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {categories.map((category, index) => (
                <li key={category.title} className="rounded-2xl border border-slate-200 bg-white p-6">
                  <span className="font-mono text-xs text-slate-500" aria-hidden="true">0{index + 1}</span>
                  <h3 className="mt-5 font-semibold">{category.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-slate-600">{category.description}</p>
                </li>
              ))}
            </ul>
            <p className="mt-6 rounded-xl border border-sky-200 bg-sky-50 px-5 py-4 text-sm leading-6 text-slate-700">
              Chat and source content are coming next. Initial content will be fictional demonstration material, not official CCRI information.
            </p>
          </section>
        </main>
        <footer className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-200 py-6 text-sm text-slate-600">
          <p>CCRI Research Laboratory Chatbot</p>
          <BackendStatus />
        </footer>
      </div>
    </>
  );
}
