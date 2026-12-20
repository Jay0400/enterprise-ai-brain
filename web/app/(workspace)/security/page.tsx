import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Chip, Facts, PageHeader, PageSkeleton, Section } from "@/components/ui";
import { apiGet, requireMe } from "@/lib/api";
import type { DocumentItem } from "@/lib/types";

export const metadata: Metadata = { title: "Security & Canary Proof" };

// The exact predicate in app/retrieval/access.py. Shown verbatim so the page explains the real rule.
const FILTER_SQL = `SELECT id FROM acl_sets
WHERE tenant_id = :tenant_id              -- from your session, never from the request
  AND (visibility = 'tenant'              -- shared with everyone in the company
       OR group_ids && :your_group_ids)   -- or shared with a group you belong to`;

export default function SecurityPage() {
  return (
    <Suspense fallback={<PageSkeleton title="Security & Canary Proof" />}>
      <Security />
    </Suspense>
  );
}

async function Security() {
  const me = await requireMe();
  const { documents } = await apiGet<{ documents: DocumentItem[] }>("/api/documents");
  const viaGroups = documents.filter((d) => d.access.visibility === "groups").length;
  const canReadLedger = me.role === "auditor" || me.role === "admin";

  return (
    <div className="mx-auto max-w-[920px]">
      <PageHeader title="Security & Canary Proof">
        How this workspace decides what you can see, and the tests that check it. Everything below
        is computed for your current session.
      </PageHeader>

      <Facts
        items={[
          { value: documents.length, label: "documents you can read" },
          { value: documents.length - viaGroups, label: "shared with everyone" },
          { value: viaGroups, label: "through your groups" },
        ]}
      />

      <Section title="1. Your access is decided by the database">
        <div className="rounded-lg border border-hairline">
          <div className="flex flex-wrap items-center gap-2 border-b border-hairline px-4 py-3 text-[13px]">
            <span className="text-muted">Signed in as</span>
            <span className="font-medium">{me.name}</span>
            <Chip>{me.role}</Chip>
            <span className="text-muted">at</span>
            <Chip>{me.tenant.slug}</Chip>
            <span className="text-muted">groups</span>
            {me.groups.length ? (
              me.groups.map((g) => (
                <Chip key={g.slug} tone="accent">
                  {g.slug}
                </Chip>
              ))
            ) : (
              <Chip>none</Chip>
            )}
          </div>
          <pre className="overflow-x-auto bg-side px-4 py-3 font-mono text-[12px] leading-5">{FILTER_SQL}</pre>
          <ul className="space-y-1.5 px-4 py-3 text-[13px] leading-5 text-muted">
            <li>Your company and groups are loaded from the database on every request, so a group change applies at once.</li>
            <li>No role bypasses it: admins and auditors read only what their groups allow.</li>
            <li>Keyword and vector search will both run inside this same filter (T06, T07), before ranking.</li>
          </ul>
        </div>
      </Section>

      <Section title="2. Canary proof">
        <div className="rounded-lg border border-hairline px-4 py-3.5 text-[13px] leading-6">
          <p>
            Every one of the 100 corpus documents carries a unique canary string. A leaked
            canary would prove that content crossed a permission boundary.
          </p>
          <ul className="mt-2 space-y-1.5 text-muted">
            <li>
              <span className="font-medium text-ink">Running now:</span> the document leak matrix signs in as each
              of the 14 seeded people and checks that they see exactly the documents the corpus
              manifest allows them, no more and no fewer. It runs on every push in CI.
            </li>
            <li>
              <span className="font-medium text-ink">Next:</span> the same check at passage level, then on search
              results and model answers, including prompt-injection attempts (T06–T13).
            </li>
          </ul>
        </div>
      </Section>

      <Section title="3. Tamper-evident audit ledger">
        <div className="rounded-lg border border-hairline px-4 py-3.5 text-[13px] leading-6">
          <p>
            Sign-ins, sign-outs and (soon) every question are written to an append-only log: the
            database rejects updates and deletes, even from the table&apos;s owner. Each entry
            also stores a SHA-256 hash that includes the previous entry&apos;s hash, so a changed,
            removed or reordered entry breaks the chain.
          </p>
          {canReadLedger ? (
            <Link href="/audit" className="mt-2 inline-block text-accent hover:underline">
              Open the Audit Ledger and verify the chain →
            </Link>
          ) : (
            <p className="mt-2 text-muted">Auditors and admins can verify the chain in the Audit Ledger.</p>
          )}
        </div>
      </Section>
    </div>
  );
}
