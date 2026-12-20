import { ChevronIcon, ClockIcon } from "@/components/icons";
import type { QueryResponse } from "@/lib/types";

/**
 * The "receipt" printed under every answer: what the access filter removed before ranking (so
 * the model never saw it), the measured time of each step, and what was cited. Every value
 * comes from the API response; with no response yet it shows dashes, never invented numbers.
 */
export function AnswerReceipt({
  response,
  readable,
  viaGroups,
}: {
  response: QueryResponse | null;
  readable: number;
  viaGroups: number;
}) {
  const t = response?.timings_ms;
  const sum = (...values: (number | undefined)[]) =>
    values.every((v) => v === undefined) ? undefined : values.reduce<number>((a, v) => a + (v ?? 0), 0);

  return (
    <details className="group mt-8 rounded-lg border border-hairline" open={response !== null}>
      <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-[13px] font-medium [&::-webkit-details-marker]:hidden">
        <ClockIcon className="text-faint" />
        Answer receipt
        <span className="ml-1 truncate text-[12px] font-normal text-faint">
          {response
            ? `audit row #${response.audit_id}${response.request_id ? ` · request ${response.request_id.slice(0, 8)}` : ""}`
            : "filled in for every answer"}
        </span>
        <ChevronIcon className="ml-auto shrink-0 text-faint transition-transform group-open:rotate-180" />
      </summary>

      <div className="grid border-t border-hairline sm:grid-cols-3">
        <ReceiptBlock title="Access, before ranking">
          <Row label="Documents you can read" value={String(readable)} />
          <Row label="via your groups" value={String(viaGroups)} />
          <Row
            label="Restricted chunks (company)"
            value={response ? response.excluded_by_access.toLocaleString("en-US") : "—"}
            hint="Chunks in your company you cannot read. Filtered inside the SQL before ranking, for every question; never shown to the model."
          />
        </ReceiptBlock>
        <ReceiptBlock title="Timings (measured)">
          <Row label="SQL ACL + BM25" value={ms(sum(t?.access, t?.bm25))} />
          <Row label="Query embedding" value={ms(t?.embed)} />
          <Row label="pgvector" value={ms(t?.vector)} />
          <Row label={`RRF k=${response?.rrf_k ?? 60}`} value={ms(t?.fuse)} />
          <Row label="LLM" value={response && t?.llm === undefined ? "not called" : ms(t?.llm)} />
          <Row label="Total" value={ms(t?.total)} strong />
        </ReceiptBlock>
        <ReceiptBlock title="Grounding" last>
          <Row label="Passages retrieved" value={response ? String(response.retrieved) : "—"} />
          <Row label="Sent to the model" value={response ? String(response.passages) : "—"} />
          <Row label="Citations" value={response ? String(response.citations.length) : "—"} strong />
          <Row label="Model" value={response?.model ?? "—"} />
        </ReceiptBlock>
      </div>
    </details>
  );
}

function ms(value: number | undefined): string {
  if (value === undefined) return "—";
  return value < 10 ? `${value.toFixed(1)} ms` : `${Math.round(value).toLocaleString("en-US")} ms`;
}

function ReceiptBlock({ title, last, children }: { title: string; last?: boolean; children: React.ReactNode }) {
  return (
    <section className={`px-4 py-3.5 ${last ? "" : "border-b border-hairline sm:border-r sm:border-b-0"}`}>
      <h3 className="mb-2 text-[11px] font-medium tracking-wide text-faint uppercase">{title}</h3>
      {children}
    </section>
  );
}

function Row({ label, value, hint, strong }: { label: string; value: string; hint?: string; strong?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-0.5 text-[12px]" title={hint}>
      <span className="text-muted">{label}</span>
      <span className={`truncate font-mono tabular-nums ${strong ? "font-semibold" : ""}`}>{value}</span>
    </div>
  );
}
