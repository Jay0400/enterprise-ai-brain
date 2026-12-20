import type { Metadata } from "next";

import { NotYetBuilt, PageHeader, Panel } from "@/components/panel";
import { requireMe } from "@/lib/api";
import type { Me } from "@/lib/types";

export const metadata: Metadata = { title: "Query" };

function formatUtc(iso: string): string {
  // Deterministic on server and client: no locale or time-zone dependence.
  return `${iso.slice(0, 10)} ${iso.slice(11, 16)} UTC`;
}

export default async function QueryPage() {
  const me = await requireMe();

  return (
    <>
      <PageHeader
        title="Query"
        description="Ask a question and get an answer that cites only documents your groups are allowed to read."
      />
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Panel title="Ask">
          <NotYetBuilt
            what="Question answering is not available yet: retrieval is built first, then cited answers."
            task="T06–T09"
          />
        </Panel>
        <AccessPanel me={me} />
      </div>
    </>
  );
}

function AccessPanel({ me }: { me: Me }) {
  const expires = new Date(me.session_expires_at).toISOString();
  return (
    <Panel title="Your access" meta="from /api/me">
      <dl className="grid grid-cols-[88px_minmax(0,1fr)] gap-x-3 gap-y-3 text-[13px]">
        <dt className="text-muted">User</dt>
        <dd className="min-w-0">
          <span className="block">{me.name}</span>
          <span className="block truncate font-mono text-[12px] text-muted">{me.email}</span>
        </dd>

        <dt className="text-muted">Tenant</dt>
        <dd>
          <span className="block">{me.tenant.name}</span>
          <span className="block font-mono text-[12px] text-muted">{me.tenant.slug}</span>
        </dd>

        <dt className="text-muted">Role</dt>
        <dd className="font-mono text-[12px]">{me.role}</dd>

        <dt className="text-muted">Groups</dt>
        <dd>
          {me.groups.length ? (
            <ul className="space-y-1">
              {me.groups.map((g) => (
                <li key={g.slug} className="flex items-baseline justify-between gap-2">
                  <span className="font-mono text-[12px]">{g.slug}</span>
                  <span className="text-[11px] text-muted">{g.kind}</span>
                </li>
              ))}
            </ul>
          ) : (
            <span className="text-muted">None: tenant-wide documents only.</span>
          )}
        </dd>

        <dt className="text-muted">Session</dt>
        <dd className="font-mono text-[12px]">expires {formatUtc(expires)}</dd>
      </dl>
    </Panel>
  );
}
