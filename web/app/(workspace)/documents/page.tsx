import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { NotYetBuilt, PageHeader, Panel } from "@/components/panel";
import { requireMe } from "@/lib/api";

export const metadata: Metadata = { title: "Documents" };

export default async function DocumentsPage() {
  const me = await requireMe();
  // Admins only. A 404 (not 403) does not confirm the page exists to other roles; the API
  // enforces the same rule independently.
  if (me.role !== "admin") notFound();

  return (
    <>
      <PageHeader
        title="Documents"
        description={`Upload documents for ${me.tenant.name} and choose which groups can read them.`}
      />
      <Panel title="Library">
        <NotYetBuilt
          what="Uploading and listing documents, with tenant-wide or group access."
          task="T05"
        />
      </Panel>
    </>
  );
}
