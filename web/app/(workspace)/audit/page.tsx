import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { NotYetBuilt, PageHeader, Panel } from "@/components/panel";
import { requireMe } from "@/lib/api";

export const metadata: Metadata = { title: "Audit Log" };

export default async function AuditPage() {
  const me = await requireMe();
  if (me.role !== "auditor") notFound(); // auditors only; the API enforces this too

  return (
    <>
      <PageHeader
        title="Audit Log"
        description={`Who asked what, when, and which documents were cited, for ${me.tenant.name} only.`}
      />
      <Panel title="Events">
        <NotYetBuilt
          what="Filtering and paging through the append-only audit log."
          task="T11"
        />
      </Panel>
    </>
  );
}
