"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";

import { SearchIcon } from "@/components/icons";
import { addRecentSearch } from "@/lib/recent-searches";
import type { AbstainReason, ApiError, Citation, QueryResponse } from "@/lib/types";

import { AnswerReceipt } from "./answer-receipt";
import { PassageDrawer } from "./passage-drawer";

type Props = {
  csrfToken: string;
  firstName: string;
  tenantName: string;
  readable: number;
  viaGroups: number;
  groups: string[];
  starters: string[];
};

const MAX_QUESTION = 1000; // POST /api/query accepts 1–1000 characters
const TIMEOUT_MS = 90_000; // above the API's 60 s model timeout

type State =
  | { kind: "idle" }
  | { kind: "asking"; question: string }
  | { kind: "done"; question: string; response: QueryResponse }
  | { kind: "error"; question: string; message: string };

export function SearchWorkspace({ csrfToken, firstName, tenantName, readable, viaGroups, groups, starters }: Props) {
  const router = useRouter();
  const [question, setQuestion] = useState("");
  const [state, setState] = useState<State>({ kind: "idle" });
  const [open, setOpen] = useState<Citation | null>(null);
  const closeDrawer = useCallback(() => setOpen(null), []);
  const response = state.kind === "done" ? state.response : null;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const q = question.trim();
    if (!q || state.kind === "asking") return;
    addRecentSearch(q);
    setOpen(null);
    setState({ kind: "asking", question: q });
    try {
      const res = await fetch("/api/query", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
        body: JSON.stringify({ question: q }),
        signal: AbortSignal.timeout(TIMEOUT_MS),
      });
      if (res.status === 401) {
        router.push("/login");
        return;
      }
      if (res.ok) {
        setState({ kind: "done", question: q, response: (await res.json()) as QueryResponse });
        return;
      }
      const body = (await res.json().catch(() => null)) as ApiError | null;
      setState({
        kind: "error",
        question: q,
        message:
          res.status === 503
            ? "The language model is unavailable right now. The failed attempt was still written to the audit log."
            : (body?.error.message ?? `The API returned ${res.status}.`),
      });
    } catch {
      setState({ kind: "error", question: q, message: "No answer within 90 seconds, or the API could not be reached." });
    }
  }

  return (
    <div className="mx-auto max-w-[760px] pt-[6vh]">
      <h1 className="text-center text-[30px] leading-tight font-semibold tracking-[-0.025em]">
        What do you need to know, {firstName}?
      </h1>
      <p className="mt-2 text-center text-[14px] text-muted">
        Answers come only from the {readable} documents you can read at {tenantName}, with citations.
      </p>

      <form onSubmit={submit} className="mt-7">
        <div className="rounded-xl border border-hairline bg-canvas focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/15">
          <div className="flex items-start gap-3 px-4 pt-3.5">
            <SearchIcon className="mt-1 shrink-0 text-faint" />
            <label htmlFor="question" className="sr-only">
              Your question
            </label>
            <textarea
              id="question"
              rows={2}
              maxLength={MAX_QUESTION}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
              placeholder="Ask about policies, projects, procedures…"
              className="min-h-12 w-full resize-none bg-transparent text-[15px] leading-6 outline-none placeholder:text-faint"
            />
          </div>
          <div className="flex items-center justify-between gap-3 px-4 pt-1 pb-3">
            <span className="truncate font-mono text-[11px] text-faint">
              scope: {readable} docs · {groups.length ? groups.join(", ") : "company-wide only"}
            </span>
            <button
              type="submit"
              disabled={!question.trim() || state.kind === "asking"}
              className="h-8 shrink-0 rounded-md bg-accent px-3.5 text-[13px] font-medium text-white hover:bg-accent/90 disabled:opacity-40"
            >
              {state.kind === "asking" ? "Asking…" : "Ask"}
            </button>
          </div>
        </div>
      </form>

      <div className="mt-4 flex flex-wrap justify-center gap-2">
        {starters.map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => setQuestion(s)}
            className="rounded-full border border-hairline px-3 py-1.5 text-[12px] text-muted hover:border-faint hover:text-ink"
          >
            {s}
          </button>
        ))}
      </div>

      {state.kind !== "idle" && (
        <section aria-live="polite" className="mt-8 rounded-lg border border-hairline px-5 py-4">
          <p className="text-[12px] text-faint">
            You asked: <span className="text-muted">{state.question}</span>
          </p>
          {state.kind === "asking" && (
            <p className="mt-3 text-[14px] text-muted">Searching the documents you can read, then asking the model…</p>
          )}
          {state.kind === "error" && (
            <p role="alert" className="mt-3 text-[14px] text-alert">
              {state.message}
            </p>
          )}
          {state.kind === "done" && <Answer response={state.response} tenantName={tenantName} onCite={setOpen} />}
        </section>
      )}

      <AnswerReceipt response={response} readable={readable} viaGroups={viaGroups} />
      <PassageDrawer citation={open} onClose={closeDrawer} />
    </div>
  );
}

const ABSTAIN: Record<AbstainReason, string> = {
  no_access: "You cannot read any documents here yet, so nothing was searched and no model was asked.",
  no_candidates: "Nothing in the documents you can read matches this question, so no model was asked.",
  model_abstained: "The passages you can read do not answer this, and the model said so instead of guessing.",
  no_valid_citations: "The model's reply cited no passage it was given, so it was withheld.",
  invalid_output: "The model's reply was malformed twice, so no answer is shown.",
};

const MARKER = /(\[\d+\])/;

function Answer({
  response,
  tenantName,
  onCite,
}: {
  response: QueryResponse;
  tenantName: string;
  onCite: (citation: Citation) => void;
}) {
  if (response.status === "insufficient_evidence" || response.answer === null) {
    return (
      <div className="mt-3">
        <p className="text-[15px] font-semibold">Not enough evidence</p>
        <p className="mt-1 text-[14px] leading-6 text-muted">
          {ABSTAIN[response.abstain_reason ?? "model_abstained"]} Answers come only from documents you can read at{" "}
          {tenantName}.
        </p>
      </div>
    );
  }
  const byN = new Map(response.citations.map((c) => [c.n, c]));
  return (
    <div className="mt-3">
      <p className="text-[15px] leading-7">
        {response.answer.split(MARKER).map((part, i) => {
          const citation = MARKER.test(part) ? byN.get(Number(part.slice(1, -1))) : undefined;
          if (!citation) return <span key={i}>{part}</span>;
          return (
            <button
              key={i}
              type="button"
              onClick={() => onCite(citation)}
              title={citation.title}
              aria-label={`Open citation ${citation.n}: ${citation.title}`}
              className="mx-0.5 rounded bg-accent-wash px-1 align-[1px] font-mono text-[11px] text-accent hover:bg-accent hover:text-white"
            >
              {citation.n}
            </button>
          );
        })}
      </p>
      <ol className="mt-4 space-y-0.5 border-t border-hairline pt-3">
        {response.citations.map((c) => (
          <li key={c.n}>
            <button
              type="button"
              onClick={() => onCite(c)}
              className="flex w-full items-baseline gap-2 rounded-md px-1.5 py-1 text-left text-[13px] hover:bg-wash"
            >
              <span className="font-mono text-[11px] text-accent">[{c.n}]</span>
              <span className="truncate font-medium">{c.title}</span>
              <span className="truncate text-[12px] text-faint">
                {[c.heading_path, c.page ? `p. ${c.page}` : ""].filter(Boolean).join(" · ")}
              </span>
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}
