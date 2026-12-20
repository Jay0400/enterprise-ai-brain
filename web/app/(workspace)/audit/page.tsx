import type { Metadata } from "next";
import { Suspense } from "react";

import {
  Chip,
  Facts,
  PageHeader,
  PageSkeleton,
  Table,
  cellClass,
  rowClass,
  utc,
} from "@/components/ui";
import { apiGet, requireMe } from "@/lib/api";
import type { AuditEvent, ChainReport } from "@/lib/types";

export const metadata: Metadata = { title: "Audit Ledger" };

const LABELS: Record<string, string> = {
  "auth.login_success": "signed in",
  "auth.login_failed": "failed sign-in",
  "auth.logout": "signed out",
  query: "asked a question",
};

const REASONS: Record<string, string> = {
  wrong_password: "wrong password",
  inactive_user: "account deactivated",
};

export default function AuditPage() {
  return (
    <Suspense fallback={<PageSkeleton title="Audit Ledger" />}>
      <Audit />
    </Suspense>
  );
}

async function Audit() {
  const me = await requireMe();
  // Auditors and admins only on the API: anyone else gets the not-found page.
  const [{ events }, chain] = await Promise.all([
    apiGet<{ events: AuditEvent[] }>("/api/audit?limit=100"),
    apiGet<ChainReport>("/api/audit/verify"),
  ]);
  const failed = events.filter((e) => e.event_type === "auth.login_failed").length;

  return (
    <div className="mx-auto max-w-[1080px]">
      <PageHeader title="Audit Ledger">
        Who did what at {me.tenant.name}, newest first. The log is append-only, and every entry is
        hash-chained to the one before it.
      </PageHeader>

      <ChainBanner chain={chain} />

      <Facts
        items={[
          { value: chain.rows, label: "entries in the chain" },
          { value: events.length, label: "latest shown" },
          { value: failed, label: "failed sign-ins shown" },
        ]}
      />

      <Table
        head={["#", "Time (UTC)", "Event", "Person", "Detail", "Entry hash"]}
        widths={["64px", "170px", "140px", "auto", "170px", "120px"]}
      >
        {events.length === 0 && (
          <tr>
            <td colSpan={6} className="px-4 py-10 text-center text-[13px] text-muted">
              No events yet.
            </td>
          </tr>
        )}
        {events.map((event) => {
          const reason = typeof event.details.reason === "string" ? event.details.reason : null;
          return (
            <tr key={event.id} className={rowClass}>
              <td className={`${cellClass} font-mono text-[12px] text-faint tabular-nums`}>{event.chain_seq}</td>
              <td className={`${cellClass} font-mono text-[12px] whitespace-nowrap text-muted`}>
                {utc(event.occurred_at)}
              </td>
              <td className={cellClass}>
                <Chip tone={event.event_type === "auth.login_failed" ? "alert" : "neutral"}>
                  {LABELS[event.event_type] ?? event.event_type}
                </Chip>
              </td>
              <td className={cellClass}>
                {event.user ? (
                  <>
                    <span className="block text-[14px] leading-5">{event.user.name}</span>
                    <span className="block truncate font-mono text-[11px] text-faint">{event.user.email}</span>
                  </>
                ) : (
                  <span className="text-faint">unknown</span>
                )}
              </td>
              <td className={`${cellClass} text-[13px] text-muted`}>
                {reason ? (REASONS[reason] ?? reason) : "—"}
              </td>
              <td className={`${cellClass} font-mono text-[11px] text-faint`} title={event.row_hash}>
                {event.row_hash.slice(0, 10)}…
              </td>
            </tr>
          );
        })}
      </Table>
      <p className="mt-3 text-[12px] text-muted">
        Questions and answers are recorded here too once asking is live. Filters and paging come
        with the full audit view (T11).
      </p>
    </div>
  );
}

function ChainBanner({ chain }: { chain: ChainReport }) {
  if (!chain.ok) {
    return (
      <div role="alert" className="mb-6 rounded-lg border border-alert/30 bg-alert-wash px-4 py-3 text-[13px] leading-5 text-alert">
        <p className="font-medium">Chain broken at entry {chain.first_bad_seq}</p>
        <p className="mt-0.5">
          {chain.problem}. The {chain.rows} entries before it verify correctly.
        </p>
      </div>
    );
  }
  return (
    <div className="mb-6 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border border-hairline px-4 py-3 text-[13px]">
      <span className="flex items-center gap-2 font-medium">
        <span className="size-1.5 rounded-full bg-accent" aria-hidden="true" />
        Chain intact
      </span>
      <span className="text-muted">
        Recomputed {chain.rows === 1 ? "the 1 entry" : `all ${chain.rows} entries`} just now; every
        hash and link matches.
      </span>
      {chain.head_hash && (
        <span className="ml-auto font-mono text-[11px] text-faint" title={chain.head_hash}>
          head {chain.head_hash.slice(0, 16)}…
        </span>
      )}
    </div>
  );
}
