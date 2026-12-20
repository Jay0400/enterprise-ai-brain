// Shared building blocks for workspace pages: page headers, facts, access chips and tables.

import type { DocumentItem } from "@/lib/types";

/** Placeholder shown while a page's session-bound data streams in. */
export function PageSkeleton({ eyebrow }: { eyebrow: string }) {
  return (
    <div aria-busy="true" aria-label="Loading">
      <p className="font-mono text-[12px] tracking-wide text-muted">{eyebrow}</p>
      <div className="mt-4 h-9 w-2/3 max-w-[520px] bg-wash" />
      <div className="mt-4 h-4 w-full max-w-[600px] bg-wash" />
      <div className="mt-10 h-16 border-y border-hairline" />
      <div className="mt-8 h-[360px] border border-hairline bg-panel" />
    </div>
  );
}

export function PageHeader({
  eyebrow,
  title,
  children,
}: {
  eyebrow: string;
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <header className="mb-8">
      <p className="font-mono text-[12px] tracking-wide text-muted">{eyebrow}</p>
      <h1 className="mt-3 text-[34px] leading-[1.1] font-medium tracking-[-0.025em] sm:text-[40px]">
        {title}
      </h1>
      {children && (
        <div className="mt-3 max-w-[68ch] text-[15px] leading-6 text-muted">{children}</div>
      )}
    </header>
  );
}

/** A row of real, labelled numbers separated by hairlines. */
export function Facts({ items }: { items: { value: React.ReactNode; label: string }[] }) {
  return (
    <dl className="mb-8 grid border-y border-hairline sm:grid-flow-col sm:auto-cols-fr">
      {items.map((item, i) => (
        <div
          key={item.label}
          className={`py-4 sm:px-5 ${i === 0 ? "sm:pl-0" : "border-t border-hairline sm:border-t-0 sm:border-l"}`}
        >
          <dt className="text-[12px] text-muted">{item.label}</dt>
          <dd className="mt-1 font-mono text-[22px] leading-none tracking-[-0.02em]">{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function AccessChip({ access }: { access: DocumentItem["access"] }) {
  if (access.visibility === "tenant") {
    return <span className="font-mono text-[11px] text-muted">everyone</span>;
  }
  return (
    <span className="flex flex-wrap gap-1">
      {access.groups.map((g) => (
        <span
          key={g.slug}
          className="border border-access/30 bg-access-wash px-1.5 py-px font-mono text-[11px] text-access"
        >
          {g.slug}
        </span>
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
    <div className="overflow-x-auto border border-hairline bg-panel">
      <table className="w-full min-w-[720px] table-fixed border-collapse text-left text-[13px]">
        {widths && (
          <colgroup>
            {widths.map((w, i) => (
              <col key={i} style={w === "auto" ? undefined : { width: w }} />
            ))}
          </colgroup>
        )}
        <thead>
          <tr className="border-b border-hairline">
            {head.map((h) => (
              <th key={h} scope="col" className="px-4 py-2.5 text-[12px] font-normal text-muted">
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

export const rowClass = "border-b border-hairline last:border-b-0 hover:bg-wash/60";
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
