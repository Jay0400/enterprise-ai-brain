import { ChevronIcon, ClockIcon } from "@/components/icons";
import type { QueryResponse } from "@/lib/types";

/**
 * The "receipt" printed under every answer: what was searched, what the access filter removed
 * before ranking (so the model never saw it), timings, and citations. With no response yet it
 * shows its layout with empty values rather than invented numbers.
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
  const ms = (value: number | undefined) => (value === undefined ? "—" : `${Math.round(value)} ms`);

  return (
    <details className="group mt-8 rounded-lg border border-hairline" open={response !== null}>
      <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-[13px] font-medium [&::-webkit-details-marker]:hidden">
        <ClockIcon className="text-faint" />
        Answer receipt
        <span className="ml-1 text-[12px] font-normal text-faint">
          {response ? `request ${response.request_id.slice(0, 8)}` : "filled in for every answer"}
        </span>
        <ChevronIcon className="ml-auto text-faint transition-transform group-open:rotate-180" />
      </summary>

      <div className="grid border-t border-hairline sm:grid-cols-3">
        <ReceiptBlock title="Access, before the model">
          <Row label="Documents in scope" value={String(readable)} />
          <Row label="via your groups" value={String(viaGroups)} />
          <Row
            label="Chunks excluded by access"
            value={response?.excluded_by_access === undefined ? "—" : String(response.excluded_by_access)}
          />
        </ReceiptBlock>
        <ReceiptBlock title="Timings">
          <Row label="Retrieve" value={ms(t?.retrieve)} />
          <Row label="Generate" value={ms(t?.generate)} />
          <Row label="Total" value={ms(t?.total)} />
        </ReceiptBlock>
        <ReceiptBlock title="Citations" last>
          {response && response.citations.length > 0 ? (
            <ol className="space-y-1.5">
              {response.citations.map((c, i) => (
                <li key={c.chunk_id} className="text-[12px] leading-5">
                  <span className="font-mono text-faint">[{i + 1}]</span> {c.title}
                </li>
              ))}
            </ol>
          ) : (
            <p className="text-[12px] leading-5 text-faint">
              Each answer lists the passages it used. No valid citation means no answer.
            </p>
          )}
        </ReceiptBlock>
      </div>
    </details>
  );
}

function ReceiptBlock({ title, last, children }: { title: string; last?: boolean; children: React.ReactNode }) {
  return (
    <section className={`px-4 py-3.5 ${last ? "" : "border-b border-hairline sm:border-r sm:border-b-0"}`}>
      <h3 className="mb-2 text-[11px] font-medium tracking-wide text-faint uppercase">{title}</h3>
      {children}
    </section>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-0.5 text-[12px]">
      <span className="text-muted">{label}</span>
      <span className="font-mono tabular-nums">{value}</span>
    </div>
  );
}
