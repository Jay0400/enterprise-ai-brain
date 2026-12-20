"use client";

import { useEffect, useRef } from "react";

import type { Citation } from "@/lib/types";

/**
 * Right-hand drawer for one cited passage: where it comes from, how each retriever ranked it,
 * and its exact text. The text is `source[char_start:char_end]` of the document, so the API's
 * highlight offsets (source positions) become local ones by subtracting `char_start`.
 */
export function PassageDrawer({ citation, onClose }: { citation: Citation | null; onClose: () => void }) {
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!citation) return;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [citation, onClose]);

  if (!citation) return null;
  const c = citation;

  return (
    <aside
      role="dialog"
      aria-modal="false"
      aria-labelledby="passage-title"
      className="fixed inset-y-0 right-0 z-30 flex w-full max-w-[460px] flex-col border-l border-hairline bg-canvas"
    >
      <header className="flex items-center gap-3 border-b border-hairline px-5 py-3.5">
        <span className="rounded bg-accent-wash px-1.5 font-mono text-[12px] text-accent">[{c.n}]</span>
        <h2 id="passage-title" className="min-w-0 flex-1 truncate text-[14px] font-semibold">
          {c.title}
        </h2>
        <button
          ref={closeRef}
          type="button"
          onClick={onClose}
          className="rounded-md px-2 py-1 text-[12px] text-muted hover:bg-wash hover:text-ink"
        >
          Close <span className="text-faint">Esc</span>
        </button>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[12px]">
          <dt className="text-muted">Section</dt>
          <dd className="truncate">{c.heading_path || "—"}</dd>
          <dt className="text-muted">Page</dt>
          <dd>{c.page ?? "—"}</dd>
          <dt className="text-muted">Source characters</dt>
          <dd className="font-mono tabular-nums">
            {c.char_start.toLocaleString("en-US")}–{c.char_end.toLocaleString("en-US")}
          </dd>
          <dt className="text-muted">Chunk</dt>
          <dd className="font-mono tabular-nums">#{c.chunk_id}</dd>
        </dl>

        <div className="mt-4 grid grid-cols-3 overflow-hidden rounded-lg border border-hairline">
          <Rank label="BM25 rank" value={c.bm25_rank === null ? "not in top 50" : `#${c.bm25_rank}`} />
          <Rank label="Vector rank" value={c.vector_rank === null ? "not in top 50" : `#${c.vector_rank}`} />
          <Rank label="RRF score" value={c.rrf_score === null ? "—" : c.rrf_score.toFixed(4)} last />
        </div>

        <h3 className="mt-5 mb-2 text-[11px] font-medium tracking-wide text-faint uppercase">Passage text</h3>
        <p className="text-[13px] leading-6 whitespace-pre-wrap">{highlighted(c)}</p>
        <p className="mt-4 text-[11px] leading-5 text-faint">
          Exact text from the source document. Highlights mark the words of your question.
        </p>
      </div>
    </aside>
  );
}

function Rank({ label, value, last }: { label: string; value: string; last?: boolean }) {
  return (
    <div className={`px-3 py-2.5 ${last ? "" : "border-r border-hairline"}`}>
      <div className="text-[11px] text-faint">{label}</div>
      <div className="mt-0.5 font-mono text-[13px] tabular-nums">{value}</div>
    </div>
  );
}

function highlighted(c: Citation): React.ReactNode[] {
  const parts: React.ReactNode[] = [];
  let at = 0;
  for (const [start, end] of c.highlights) {
    const from = start - c.char_start;
    const to = end - c.char_start;
    if (from < at || to > c.text.length || from >= to) continue; // ignore anything malformed
    if (from > at) parts.push(c.text.slice(at, from));
    parts.push(
      <mark key={start} className="rounded-sm bg-accent-wash px-0.5 text-ink">
        {c.text.slice(from, to)}
      </mark>,
    );
    at = to;
  }
  parts.push(c.text.slice(at));
  return parts;
}
