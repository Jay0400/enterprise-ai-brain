import type { Metadata } from "next";
import { Suspense } from "react";

import {
  AccessChip,
  DocumentTitle,
  Facts,
  PageHeader,
  Table,
  cellClass,
  fileSize,
  fileType,
  rowClass,
  PageSkeleton,
} from "@/components/ui";
import { apiGet, requireMe } from "@/lib/api";
import type { DocumentItem } from "@/lib/types";

export const metadata: Metadata = { title: "Library" };

export default function LibraryPage() {
  return (
    <Suspense fallback={<PageSkeleton eyebrow="LIBRARY" />}>
      <Library />
    </Suspense>
  );
}

async function Library() {
  const me = await requireMe();
  const { documents } = await apiGet<{ documents: DocumentItem[] }>("/api/documents");

  const viaGroups = documents.filter((d) => d.access.visibility === "groups");
  const shared = documents.filter((d) => d.access.visibility === "tenant");
  const myGroups = me.groups.map((g) => g.name).join(", ");

  return (
    <>
      <PageHeader eyebrow={`LIBRARY · ${me.tenant.slug}`} title={`${documents.length} documents you can read`}>
        Everything else at {me.tenant.name} is filtered out by the database before it can be
        listed, searched or shown to the AI model. This list comes straight from{" "}
        <code className="font-mono text-[13px] text-ink">GET /api/documents</code> for your session.
      </PageHeader>

      <Facts
        items={[
          { value: documents.length, label: "readable by you" },
          { value: shared.length, label: `shared with everyone at ${me.tenant.slug}` },
          { value: viaGroups.length, label: myGroups ? `through ${myGroups}` : "through groups (you have none)" },
        ]}
      />

      {viaGroups.length > 0 && (
        <Section title="Through your groups" count={viaGroups.length}>
          <DocumentRows documents={viaGroups} />
        </Section>
      )}
      <Section title={`Shared with everyone at ${me.tenant.name}`} count={shared.length}>
        <DocumentRows documents={shared} />
      </Section>
    </>
  );
}

function Section({
  title,
  count,
  children,
}: {
  title: string;
  count: number;
  children: React.ReactNode;
}) {
  return (
    <section className="mb-10">
      <h2 className="mb-3 flex items-baseline gap-3 text-[17px] font-medium tracking-[-0.01em]">
        {title}
        <span className="font-mono text-[12px] font-normal text-muted">{count}</span>
      </h2>
      {children}
    </section>
  );
}

function DocumentRows({ documents }: { documents: DocumentItem[] }) {
  return (
    <Table head={["Document", "Type", "Access", "Size"]} widths={["auto", "80px", "240px", "100px"]}>
      {documents.map((doc) => (
        <tr key={doc.id} className={rowClass}>
          <td className={cellClass}>
            <DocumentTitle doc={doc} />
          </td>
          <td className={`${cellClass} font-mono text-[11px] text-muted`}>{fileType(doc.mime_type)}</td>
          <td className={cellClass}>
            <AccessChip access={doc.access} />
          </td>
          <td className={`${cellClass} font-mono text-[11px] whitespace-nowrap text-muted`}>
            {fileSize(doc.size_bytes)}
          </td>
        </tr>
      ))}
    </Table>
  );
}
