"use client";

import { useState } from "react";

import type { ApiError, ChainReport } from "@/lib/types";

/**
 * One click recomputes every SHA-256 link of this company's audit chain on the server
 * (GET /api/audit/verify) and shows the result: intact with the head hash, or where it broke.
 */
export function VerifyChain() {
  const [state, setState] = useState<
    { kind: "idle" } | { kind: "busy" } | { kind: "done"; report: ChainReport } | { kind: "error"; message: string }
  >({ kind: "idle" });

  async function verify() {
    setState({ kind: "busy" });
    try {
      const response = await fetch("/api/audit/verify", { signal: AbortSignal.timeout(30_000) });
      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as ApiError | null;
        setState({ kind: "error", message: body?.error.message ?? `The API returned ${response.status}.` });
        return;
      }
      setState({ kind: "done", report: (await response.json()) as ChainReport });
    } catch {
      setState({ kind: "error", message: "The API could not be reached." });
    }
  }

  const report = state.kind === "done" ? state.report : null;
  const broken = report !== null && !report.verified;
  return (
    <div
      role={broken ? "alert" : undefined}
      className={`mb-6 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border px-4 py-3 text-[13px] ${
        broken ? "border-alert/30 bg-alert-wash text-alert" : "border-hairline"
      }`}
    >
      <button
        type="button"
        onClick={verify}
        disabled={state.kind === "busy"}
        className="h-8 rounded-md bg-accent px-3.5 text-[13px] font-medium text-white hover:bg-accent/90 disabled:opacity-40"
      >
        {state.kind === "busy" ? "Verifying…" : "Verify Chain Integrity"}
      </button>
      {state.kind === "idle" && (
        <span className="text-muted">
          Recomputes every entry&apos;s SHA-256 hash and its link to the previous entry, on the server, now.
        </span>
      )}
      {state.kind === "error" && <span className="text-alert">{state.message}</span>}
      {report?.verified && (
        <>
          <span className="flex items-center gap-2 font-medium">
            <span className="size-1.5 rounded-full bg-accent" aria-hidden="true" />
            Verified: {report.rows.toLocaleString("en-US")} {report.rows === 1 ? "entry" : "entries"} intact
          </span>
          <span className="text-muted">checked {new Date(report.checked_at).toISOString().slice(11, 19)} UTC</span>
          {report.head_hash && (
            <span className="ml-auto font-mono text-[11px] text-faint" title={report.head_hash}>
              head {report.head_hash.slice(0, 16)}…
            </span>
          )}
        </>
      )}
      {broken && (
        <span>
          <span className="font-medium">Chain broken at entry {report.first_bad_seq}:</span> {report.problem}. The{" "}
          {report.rows} entries before it verify correctly.
        </span>
      )}
    </div>
  );
}
