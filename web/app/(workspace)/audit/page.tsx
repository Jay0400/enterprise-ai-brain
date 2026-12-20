import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Chip, Facts, PageHeader, PageSkeleton, Table, cellClass, rowClass, utc } from "@/components/ui";
import { apiGet, requireMe } from "@/lib/api";
import type { AuditEvent, Paged } from "@/lib/types";

import { VerifyChain } from "./verify-chain";

export const metadata: Metadata = { title: "Audit Ledger" };

const PAGE_SIZE = 50;

const LABELS: Record<string, string> = {
  "auth.login_success": "signed in",
  "auth.login_failed": "failed sign-in",
  "auth.logout": "signed out",
  query: "asked a question",
  "admin.document_upload": "uploaded",
  "admin.document_access_change": "changed access",
  "admin.document_delete": "deleted document",
  "admin.user_change": "changed a person",
  "admin.group_change": "created a group",
  "ingest.document": "indexed",
};

// Filter tabs: each maps to the event types it shows (GET /api/audit?event_type=...).
const FILTERS: Record<string, { label: string; types: string[] }> = {
  all: { label: "All", types: [] },
  questions: { label: "Questions", types: ["query"] },
  admin: {
    label: "Admin changes",
    types: [
      "admin.document_upload",
      "admin.document_access_change",
      "admin.document_delete",
      "admin.user_change",
      "admin.group_change",
    ],
  },
  auth: { label: "Sign-ins", types: ["auth.login_success", "auth.login_failed", "auth.logout"] },
};

const REASONS: Record<string, string> = {
  wrong_password: "wrong password",
  inactive_user: "account deactivated",
};

const STATUS: Record<string, string> = {
  answered: "answered",
  insufficient_evidence: "not enough evidence",
  error: "error",
};

export default function AuditPage({ searchParams }: PageProps<"/audit">) {
  return (
    <Suspense fallback={<PageSkeleton title="Audit Ledger" />}>
      <Audit searchParams={searchParams} />
    </Suspense>
  );
}

async function Audit({ searchParams }: { searchParams: PageProps<"/audit">["searchParams"] }) {
  const me = await requireMe();
  const { show, cursor } = await searchParams;
  const filter = typeof show === "string" && show in FILTERS ? show : "all";
  const params = new URLSearchParams({ limit: String(PAGE_SIZE) });
  FILTERS[filter].types.forEach((t) => params.append("event_type", t));
  if (typeof cursor === "string") params.set("cursor", cursor);
  // Auditors and admins only on the API: anyone else gets the not-found page.
  const { events, next_cursor } = await apiGet<{ events: AuditEvent[] } & Paged>(`/api/audit?${params}`);
  const questions = events.filter((e) => e.event_type === "query").length;
  const failed = events.filter((e) => e.event_type === "auth.login_failed").length;
  const href = (extra: Record<string, string>) => {
    const q = new URLSearchParams({ ...(filter === "all" ? {} : { show: filter }), ...extra });
    return q.size ? `/audit?${q}` : "/audit";
  };

  return (
    <div className="mx-auto max-w-[1080px]">
      <PageHeader title="Audit Ledger">
        Who did what at {me.tenant.name}, newest first: every question with its answer and cited documents, every
        admin change, every sign-in. The log is append-only, and every entry is hash-chained to the one before it.
      </PageHeader>

      <VerifyChain />

      <Facts
        items={[
          { value: events.length, label: typeof cursor === "string" ? "entries on this page" : "latest entries shown" },
          { value: questions, label: "questions on this page" },
          { value: failed, label: "failed sign-ins on this page" },
        ]}
      />

      <nav aria-label="Filter" className="mb-3 flex flex-wrap gap-1.5 text-[13px]">
        {Object.entries(FILTERS).map(([key, f]) => (
          <Link
            key={key}
            href={key === "all" ? "/audit" : `/audit?show=${key}`}
            aria-current={key === filter ? "page" : undefined}
            className={`rounded-full border px-3 py-1 ${
              key === filter ? "border-accent bg-accent-wash text-accent" : "border-hairline text-muted hover:text-ink"
            }`}
          >
            {f.label}
          </Link>
        ))}
      </nav>

      <Table
        head={["#", "Time (UTC)", "Event", "Person", "Detail", "Entry hash"]}
        widths={["64px", "160px", "140px", "180px", "auto", "110px"]}
      >
        {events.length === 0 && (
          <tr>
            <td colSpan={6} className="px-4 py-10 text-center text-[13px] text-muted">
              No events {filter === "all" ? "yet" : "of this kind"}.
            </td>
          </tr>
        )}
        {events.map((event) => (
          <tr key={event.id} className={rowClass}>
            <td className={`${cellClass} font-mono text-[12px] text-faint tabular-nums`}>{event.chain_seq}</td>
            <td className={`${cellClass} font-mono text-[12px] whitespace-nowrap text-muted`}>
              {utc(event.occurred_at)}
            </td>
            <td className={cellClass}>
              <Chip
                tone={
                  event.event_type === "auth.login_failed" || event.query?.status === "error" ? "alert" : "neutral"
                }
              >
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
                <span className="text-faint">system</span>
              )}
            </td>
            <td className={`${cellClass} text-[13px] text-muted`}>
              <Detail event={event} />
            </td>
            <td className={`${cellClass} font-mono text-[11px] text-faint`} title={event.row_hash}>
              {event.row_hash.slice(0, 10)}…
            </td>
          </tr>
        ))}
      </Table>

      <nav aria-label="Pages" className="mt-3 flex justify-end gap-3 text-[13px]">
        {typeof cursor === "string" && (
          <Link href={href({})} className="text-muted hover:text-ink">
            Newest
          </Link>
        )}
        {next_cursor && (
          <Link href={href({ cursor: next_cursor })} className="text-accent hover:underline">
            Older entries
          </Link>
        )}
      </nav>
    </div>
  );
}

function str(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function num(value: unknown): number | null {
  return typeof value === "number" ? value : null;
}

function Detail({ event }: { event: AuditEvent }) {
  const d = event.details;
  const q = event.query;
  if (q) {
    const cited = q.cited_documents.map((doc) => doc.title ?? "deleted document");
    return (
      <div className="min-w-0">
        <p className="line-clamp-2 text-ink" title={q.question ?? undefined}>
          “{q.question}”
        </p>
        <p className="mt-0.5 text-[12px]">
          {STATUS[q.status ?? ""] ?? q.status}
          {cited.length > 0 && <> · cites {cited.join(", ")}</>}
          {q.status === "error" && str(d.stage) && <> · failed at {str(d.stage)}</>}
        </p>
      </div>
    );
  }
  switch (event.event_type) {
    case "auth.login_failed": {
      const reason = str(d.reason);
      return <>{reason ? (REASONS[reason] ?? reason) : "—"}</>;
    }
    case "admin.document_upload":
    case "ingest.document":
    case "admin.document_delete": {
      const chunks = num(d.chunk_count);
      const readers = num(d.readers);
      return (
        <>
          {str(d.title) ?? "a document"}
          {chunks !== null && ` · ${chunks} chunks`}
          {readers !== null && ` · ${readers} readers lost access`}
        </>
      );
    }
    case "admin.document_access_change": {
      const side = (v: unknown) => {
        const s = v as { visibility?: string; groups?: string[] } | undefined;
        return s?.visibility === "tenant" ? "everyone" : (s?.groups ?? []).join(", ");
      };
      return (
        <>
          {str(d.title)}: {side(d.before)} → {side(d.after)} · {num(d.users_gaining) ?? 0} gained,{" "}
          {num(d.users_losing) ?? 0} lost
        </>
      );
    }
    case "admin.user_change": {
      const changes = d.changes && typeof d.changes === "object" ? Object.keys(d.changes) : [];
      return (
        <>
          {str(d.action) === "create" ? "created" : "updated"} person #{num(d.target_user_id)}
          {changes.length > 0 && ` · ${changes.join(", ")}`}
          {num(d.users_losing) ? ` · ${num(d.users_losing)} lost access` : ""}
        </>
      );
    }
    case "admin.group_change":
      return <>{str(d.slug)}</>;
    default:
      return <>—</>;
  }
}
