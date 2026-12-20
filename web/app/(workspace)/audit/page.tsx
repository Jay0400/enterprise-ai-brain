import type { Metadata } from "next";
import { Suspense } from "react";

import { Facts, PageHeader, Table, cellClass, rowClass, utc, PageSkeleton } from "@/components/ui";
import { apiGet, requireMe } from "@/lib/api";
import type { AuditEvent } from "@/lib/types";

export const metadata: Metadata = { title: "Audit log" };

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
    <Suspense fallback={<PageSkeleton eyebrow="AUDIT LOG" />}>
      <Audit />
    </Suspense>
  );
}

async function Audit() {
  const me = await requireMe();
  // Auditor-only on the API: a 403 for any other role renders the not-found page.
  const { events } = await apiGet<{ events: AuditEvent[] }>("/api/audit?limit=100");
  const failed = events.filter((e) => e.event_type === "auth.login_failed").length;
  const people = new Set(events.flatMap((e) => (e.user ? [e.user.id] : []))).size;

  return (
    <>
      <PageHeader eyebrow={`AUDIT LOG · ${me.tenant.slug}`} title="Who did what, and when">
        The latest events at {me.tenant.name}, newest first. The log is append-only: the database
        rejects any update, delete or truncate, even from the account that owns the table.
      </PageHeader>

      <Facts
        items={[
          { value: events.length, label: "latest events shown" },
          { value: people, label: "people involved" },
          { value: failed, label: "failed sign-ins" },
        ]}
      />

      <Table
        head={["Time (UTC)", "Event", "Person", "Detail"]}
        widths={["190px", "160px", "auto", "220px"]}
      >
        {events.length === 0 && (
          <tr>
            <td colSpan={4} className="px-4 py-10 text-center text-[13px] text-muted">
              No events yet.
            </td>
          </tr>
        )}
        {events.map((event) => {
          const reason = typeof event.details.reason === "string" ? event.details.reason : null;
          const isFailure = event.event_type === "auth.login_failed";
          return (
            <tr key={event.id} className={rowClass}>
              <td className={`${cellClass} font-mono text-[12px] whitespace-nowrap text-muted`}>
                {utc(event.occurred_at)}
              </td>
              <td className={cellClass}>
                <span
                  className={[
                    "border px-1.5 py-px font-mono text-[11px] whitespace-nowrap",
                    isFailure ? "border-alert/30 bg-alert-wash text-alert" : "border-hairline",
                  ].join(" ")}
                >
                  {LABELS[event.event_type] ?? event.event_type}
                </span>
              </td>
              <td className={cellClass}>
                {event.user ? (
                  <>
                    <span className="block text-[14px] leading-5">{event.user.name}</span>
                    <span className="block font-mono text-[11px] text-faint">{event.user.email}</span>
                  </>
                ) : (
                  <span className="text-faint">unknown</span>
                )}
              </td>
              <td className={`${cellClass} text-[13px] text-muted`}>
                {reason ? (REASONS[reason] ?? reason) : "—"}
              </td>
            </tr>
          );
        })}
      </Table>
      <p className="mt-3 text-[12px] text-muted">
        Questions and answers are recorded here too once asking is live. Filters and paging come
        with the full audit view.
      </p>
    </>
  );
}
