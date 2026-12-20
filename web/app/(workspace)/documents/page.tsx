import type { Metadata } from "next";
import { Suspense } from "react";

import {
  AccessChip,
  DocumentTitle,
  Facts,
  PageHeader,
  Table,
  cellClass,
  fileType,
  rowClass,
  PageSkeleton,
} from "@/components/ui";
import { apiGet, requireMe } from "@/lib/api";
import type { DocumentItem } from "@/lib/types";

export const metadata: Metadata = { title: "Access control" };

export default function AccessControlPage() {
  return (
    <Suspense fallback={<PageSkeleton eyebrow="ACCESS CONTROL" />}>
      <AccessControl />
    </Suspense>
  );
}

async function AccessControl() {
  const me = await requireMe();
  // Admin-only on the API: a 403 for any other role renders the not-found page.
  const [all, readable] = await Promise.all([
    apiGet<{ documents: DocumentItem[] }>("/api/admin/documents"),
    apiGet<{ documents: DocumentItem[] }>("/api/documents"),
  ]);
  const mine = new Set(readable.documents.map((d) => d.id));
  const restricted = all.documents.filter((d) => d.access.visibility === "groups");

  return (
    <>
      <PageHeader eyebrow={`ACCESS CONTROL · ${me.tenant.slug}`} title="Who can read what">
        Every document at {me.tenant.name} and the groups allowed to read it. As an admin you
        manage access, but you get no read bypass: the last column shows what your own groups
        let you read.
      </PageHeader>

      <Facts
        items={[
          { value: all.documents.length, label: "documents in the company" },
          { value: all.documents.length - restricted.length, label: "readable by everyone" },
          { value: restricted.length, label: "restricted to groups" },
          { value: `${mine.size}/${all.documents.length}`, label: "readable by you" },
        ]}
      />

      <Table
        head={["Document", "Type", "Who can read it", "You"]}
        widths={["auto", "80px", "260px", "120px"]}
      >
        {all.documents.map((doc) => (
          <tr key={doc.id} className={rowClass}>
            <td className={cellClass}>
              <DocumentTitle doc={doc} />
            </td>
            <td className={`${cellClass} font-mono text-[11px] text-muted`}>
              {fileType(doc.mime_type)}
            </td>
            <td className={cellClass}>
              <AccessChip access={doc.access} />
            </td>
            <td className={`${cellClass} font-mono text-[11px] whitespace-nowrap`}>
              {mine.has(doc.id) ? (
                <span className="text-access">can read</span>
              ) : (
                <span className="text-faint">no access</span>
              )}
            </td>
          </tr>
        ))}
      </Table>
      <p className="mt-3 text-[12px] text-muted">
        Changing who can read a document, uploads and deletions arrive with the admin tools.
      </p>
    </>
  );
}
