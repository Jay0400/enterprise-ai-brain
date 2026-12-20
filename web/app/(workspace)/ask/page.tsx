import type { Metadata } from "next";
import { Suspense } from "react";
import Link from "next/link";

import { PageHeader, PageSkeleton } from "@/components/ui";
import { apiGet, requireMe } from "@/lib/api";
import type { DocumentItem } from "@/lib/types";

export const metadata: Metadata = { title: "Ask" };

const PIPELINE = [
  ["Filter", "Postgres limits the search to the documents your groups can read."],
  ["Search", "Keyword (BM25) and meaning-based (vector) search run inside that filter."],
  ["Answer", "A local model answers from the top passages and must cite them."],
  ["Check", "Citations outside the passages are dropped; no valid citation means no answer."],
  ["Audit", "The question, answer and cited passages are written to the audit log."],
];

export default function AskPage() {
  return (
    <Suspense fallback={<PageSkeleton eyebrow="ASK" />}>
      <Ask />
    </Suspense>
  );
}

async function Ask() {
  const me = await requireMe();
  const { documents } = await apiGet<{ documents: DocumentItem[] }>("/api/documents");

  return (
    <>
      <PageHeader eyebrow={`ASK · ${me.tenant.slug}`} title="Ask a question">
        Answers will come only from the {documents.length} documents you can read, with
        citations. Asking is the next part being built; the access rules it relies on are already
        live in your <Link href="/" className="text-ink underline underline-offset-2">Library</Link>.
      </PageHeader>

      <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="border border-hairline bg-panel">
          <label htmlFor="question" className="block border-b border-hairline px-4 py-3 text-[13px] font-medium">
            Your question
          </label>
          <textarea
            id="question"
            disabled
            rows={5}
            placeholder="e.g. How many days of annual leave do I get?"
            className="block w-full resize-none bg-panel px-4 py-3 text-[15px] outline-none placeholder:text-faint disabled:cursor-not-allowed"
          />
          <div className="flex items-center justify-between border-t border-hairline px-4 py-3">
            <span className="font-mono text-[11px] text-muted">
              searches {documents.length} documents · {me.groups.length ? me.groups.map((g) => g.slug).join(", ") : "no groups"}
            </span>
            <button
              type="button"
              disabled
              className="h-9 bg-ink px-4 text-[13px] font-medium text-canvas opacity-30"
            >
              Ask
            </button>
          </div>
        </div>

        <section>
          <h2 className="mb-3 text-[13px] font-medium">How an answer is made</h2>
          <ol className="border-t border-ink">
            {PIPELINE.map(([step, text], i) => (
              <li key={step} className="grid grid-cols-[28px_minmax(0,1fr)] gap-x-2 border-b border-hairline py-3">
                <span className="font-mono text-[11px] text-muted">{String(i + 1).padStart(2, "0")}</span>
                <span>
                  <span className="block text-[13px] font-medium">{step}</span>
                  <span className="block text-[13px] leading-5 text-muted">{text}</span>
                </span>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </>
  );
}
