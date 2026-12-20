// Shared building blocks for workspace pages: headers, facts, access chips and tables.

import type { DocumentItem } from "@/lib/types";

/** Placeholder shown while a page's session-bound data streams in. */
export function PageSkeleton({ title }: { title: string }) {
  return (
    <div aria-busy="true" aria-label="Loading" className="mx-auto max-w-[1080px]">
      <h1 className="text-[26px] font-semibold tracking-[-0.02em]">{title}</h1>
      <div className="mt-3 h-4 w-full max-w-[560px] rounded bg-wash" />
      <div className="mt-8 h-20 rounded-lg border border-hairline" />
      <div className="mt-6 h-[360px] rounded-lg border border-hairline" />
    </div>
  );
}

export function PageHeader({
  title,
  children,
  actions,
}: {
  title: string;
  children?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <header className="mb-7 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-[26px] leading-tight font-semibold tracking-[-0.02em]">{title}</h1>
        {children && (
          <div className="mt-2 max-w-[70ch] text-[14px] leading-6 text-muted">{children}</div>
        )}
      </div>
      {actions}
    </header>
  );
}

/** A row of real, labelled numbers. */
export function Facts({ items }: { items: { value: React.ReactNode; label: string }[] }) {
  return (
    <dl className="mb-7 grid overflow-hidden rounded-lg border border-hairline sm:auto-cols-fr sm:grid-flow-col">
      {items.map((item, i) => (
        <div
          key={item.label}
          className={`px-5 py-4 ${i === 0 ? "" : "border-t border-hairline sm:border-t-0 sm:border-l"}`}
        >
          <dt className="text-[12px] text-muted">{item.label}</dt>
          <dd className="mt-1 text-[22px] leading-none font-semibold tracking-[-0.02em] tabular-nums">
            {item.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

type Tone = "neutral" | "accent" | "alert";
const TONES: Record<Tone, string> = {
  neutral: "border-hairline text-muted",
  accent: "border-accent/25 bg-accent-wash text-accent",
  alert: "border-alert/25 bg-alert-wash text-alert",
};

export function Chip({ children, tone = "neutral" }: { children: React.ReactNode; tone?: Tone }) {
  return (
    <span
      className={`inline-flex items-center rounded border px-1.5 py-px font-mono text-[11px] whitespace-nowrap ${TONES[tone]}`}
    >
      {children}
    </span>
  );
}

export function AccessChip({ access }: { access: DocumentItem["access"] }) {
  if (access.visibility === "tenant") return <Chip>everyone</Chip>;
  return (
    <span className="flex flex-wrap gap-1">
      {access.groups.map((g) => (
        <Chip key={g.slug} tone="accent">
          {g.slug}
        </Chip>
      ))}
    </span>
  );
}

const TYPES: Record<string, string> = {
  "text/markdown": "MD",
  "text/plain": "TXT",
  "application/pdf": "PDF",
};

export function fileType(mime: string): string {
  return TYPES[mime] ?? mime;
}

export function fileSize(bytes: number): string {
  return bytes < 1024 ? `${bytes} B` : `${(bytes / 1024).toFixed(1)} KB`;
}

/** Deterministic UTC timestamp (no locale or time-zone dependence between server and client). */
export function utc(iso: string): string {
  const d = new Date(iso).toISOString();
  return `${d.slice(0, 10)} ${d.slice(11, 19)}`;
}

/**
 * A bordered table. `widths` fixes column widths (CSS lengths, "auto" for the flexible column)
 * so tables of the same kind line up on one page.
 */
export function Table({
  head,
  widths,
  children,
}: {
  head: string[];
  widths?: string[];
  children: React.ReactNode;
}) {
  return (
    <div className="overflow-x-auto rounded-lg border border-hairline">
      <table className="w-full min-w-[720px] table-fixed border-collapse text-left text-[13px]">
        {widths && (
          <colgroup>
            {widths.map((w, i) => (
              <col key={i} style={w === "auto" ? undefined : { width: w }} />
            ))}
          </colgroup>
        )}
        <thead className="bg-side">
          <tr className="border-b border-hairline">
            {head.map((h) => (
              <th key={h} scope="col" className="px-4 py-2.5 text-[12px] font-medium text-muted">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

export const rowClass = "border-b border-hairline last:border-b-0 hover:bg-side/60";
export const cellClass = "px-4 py-3 align-baseline";

export function DocumentTitle({ doc }: { doc: DocumentItem }) {
  return (
    <>
      <span className="block text-[14px] leading-5">{doc.title}</span>
      <span className="block truncate font-mono text-[11px] text-faint" title={doc.filename}>
        {doc.filename}
      </span>
    </>
  );
}

export function Section({
  title,
  count,
  children,
}: {
  title: string;
  count?: number;
  children: React.ReactNode;
}) {
  return (
    <section className="mb-9">
      <h2 className="mb-3 flex items-baseline gap-2 text-[15px] font-semibold tracking-[-0.01em]">
        {title}
        {count !== undefined && (
          <span className="text-[12px] font-normal text-faint tabular-nums">{count}</span>
        )}
      </h2>
      {children}
    </section>
  );
}
