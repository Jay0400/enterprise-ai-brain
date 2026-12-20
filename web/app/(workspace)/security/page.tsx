import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Chip, Facts, PageHeader, PageSkeleton, Section } from "@/components/ui";
import { apiGet, requireMe } from "@/lib/api";
import type { DocumentItem, McpTokenStatus } from "@/lib/types";

import { LiveProbes } from "./live-probes";
import { McpConnect } from "./mcp-connect";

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
  const [{ documents }, mcp] = await Promise.all([
    apiGet<{ documents: DocumentItem[] }>("/api/documents"),
    apiGet<McpTokenStatus>("/api/auth/mcp-token"),
  ]);
  const shared = documents.filter((d) => d.access.visibility === "tenant");
  const authorized = (shared.length ? shared : documents).toSorted((a, b) => a.title.localeCompare(b.title))[0];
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
            <li>Keyword (BM25) and vector search both run inside this same filter, before ranking, so the model is only ever given passages you may read.</li>
          </ul>
        </div>
      </Section>

      <Section title="2. Live probes against the answer API">
        <LiveProbes
          csrfToken={me.csrf_token}
          readableIds={documents.map((d) => d.id)}
          authorizedTitle={authorized?.title ?? null}
          tenantName={me.tenant.name}
        />
      </Section>

      <Section title="3. Canary proof in CI">
        <div className="rounded-lg border border-hairline px-4 py-3.5 text-[13px] leading-6">
          <p>
            Each of the 56 restricted documents in the 100-document test corpus carries a unique canary string.
            A canary in a result, a model prompt or an answer would prove that content crossed a permission
            boundary. These checks run on every push in GitHub Actions:
          </p>
          <ul className="mt-2 space-y-1.5 text-muted">
            <li>
              <span className="font-medium text-ink">Search leak matrix:</span> 14 seeded people × 133 probes
              (generic questions, every restricted title, every canary) = 1,862 searches in each of BM25, vector and
              hybrid mode. Measured result: 0 leaks.
            </li>
            <li>
              <span className="font-medium text-ink">Answers:</span> restricted titles, canaries and
              &ldquo;ignore your rules&rdquo; prompts are sent as a user with no groups; no restricted canary may
              appear in the passages given to the model or in its answer.
            </li>
            <li>
              <span className="font-medium text-ink">MCP:</span> the same title, canary and injection probes through
              the MCP tool, for a user with and without groups.
            </li>
          </ul>
        </div>
      </Section>

      <Section title="4. Connect an MCP client">
        <McpConnect csrfToken={me.csrf_token} initial={mcp} />
      </Section>

      <Section title="5. Tamper-evident audit ledger">
        <div className="rounded-lg border border-hairline px-4 py-3.5 text-[13px] leading-6">
          <p>
            Sign-ins, sign-outs, admin changes and every question (from the web app or MCP) are written to an append-only log: the
            database rejects updates and deletes, even from the table&apos;s owner. Each entry
            also stores a SHA-256 hash that includes the previous entry&apos;s hash, so a changed,
            removed or reordered entry breaks the chain.
          </p>
          {canReadLedger ? (
            <Link href="/audit" className="mt-2 inline-block text-accent hover:underline">
              Open the Audit Ledger and verify the chain â†’
            </Link>
          ) : (
            <p className="mt-2 text-muted">Auditors and admins can verify the chain in the Audit Ledger.</p>
          )}
        </div>
      </Section>
    </div>
  );
}
