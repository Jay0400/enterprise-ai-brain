"use client";

import { useState } from "react";

import { SearchIcon } from "@/components/icons";
import { addRecentSearch } from "@/lib/recent-searches";
import type { QueryResponse } from "@/lib/types";

import { AnswerReceipt } from "./answer-receipt";

type Props = {
  firstName: string;
  tenantName: string;
  readable: number;
  viaGroups: number;
  groups: string[];
  starters: string[];
};

const MAX_QUESTION = 1000; // POST /api/query accepts 1–1000 characters

export function SearchWorkspace({ firstName, tenantName, readable, viaGroups, groups, starters }: Props) {
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState<string | null>(null);
  // Filled from POST /api/query once T09 ships; until then nothing is sent anywhere.
  const response: QueryResponse | null = null;

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const q = question.trim();
    if (!q) return;
    addRecentSearch(q);
    setAsked(q);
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
              disabled={!question.trim()}
              className="h-8 shrink-0 rounded-md bg-accent px-3.5 text-[13px] font-medium text-white hover:bg-accent/90 disabled:opacity-40"
            >
              Ask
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

      {asked && (
        <div role="status" className="mt-8 rounded-lg border border-hairline bg-side px-4 py-3 text-[13px] leading-5">
          <p className="font-medium">Answering is not connected yet.</p>
          <p className="mt-0.5 text-muted">
            Retrieval and cited answers arrive with the next tasks (T05–T09). Your question
            “{asked}” was saved to this tab&apos;s recent searches only; it was not sent to the
            server or any model.
          </p>
        </div>
      )}

      <AnswerReceipt response={response} readable={readable} viaGroups={viaGroups} />
    </div>
  );
}
