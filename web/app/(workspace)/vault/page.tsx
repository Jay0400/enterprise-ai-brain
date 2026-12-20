import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import {
  AccessChip,
  Chip,
  DocumentTitle,
  Facts,
  PageHeader,
  PageSkeleton,
  Section,
  Table,
  cellClass,
  fileSize,
  fileType,
  rowClass,
} from "@/components/ui";
import { apiGet, requireMe } from "@/lib/api";
import type { AdminDocumentItem, DocumentItem, GroupItem, Paged } from "@/lib/types";

import { ManageAccess } from "./manage-access";
import { UploadForm } from "./upload-form";

export const metadata: Metadata = { title: "Document Vault" };

export default function VaultPage({ searchParams }: PageProps<"/vault">) {
  return (
    <Suspense fallback={<PageSkeleton title="Document Vault" />}>
      <Vault searchParams={searchParams} />
    </Suspense>
  );
}

async function Vault({ searchParams }: { searchParams: PageProps<"/vault">["searchParams"] }) {
  const me = await requireMe();
  const { view, cursor } = await searchParams;
  const companyView = me.role === "admin" && view === "company";
  const page = typeof cursor === "string" ? `&cursor=${encodeURIComponent(cursor)}` : "";

  const readable = await apiGet<{ documents: DocumentItem[] }>("/api/documents");
  // Admin-only on the API: the whole company, to show who can read what and how it is indexed.
  const [all, groups] = companyView
    ? await Promise.all([
        apiGet<{ documents: AdminDocumentItem[] } & Paged>(`/api/admin/documents?limit=100${page}`),
        apiGet<{ groups: GroupItem[] }>("/api/admin/groups?limit=200"),
      ])
    : [null, null];

  const tabs =
    me.role === "admin" ? (
      <nav aria-label="Vault view" className="flex rounded-lg border border-hairline p-0.5 text-[13px]">
        <Tab href="/vault" active={!companyView}>
          Readable by you
        </Tab>
        <Tab href="/vault?view=company" active={companyView}>
          Whole company
        </Tab>
      </nav>
    ) : null;

  if (all && groups) {
    const mine = new Set(readable.documents.map((d) => d.id));
    const restricted = all.documents.filter((d) => d.access.visibility === "groups").length;
    const chunks = all.documents.reduce((sum, d) => sum + d.chunk_count, 0);
    const notIndexed = all.documents.filter((d) => d.chunk_count === 0).length;
    return (
      <div className="mx-auto max-w-[1080px]">
        <PageHeader title="Document Vault" actions={tabs}>
          Every document at {me.tenant.name}, who can read it, and how it is indexed for search.
          Admins manage access but get no read bypass: the last column shows what your own groups
          let you read.
        </PageHeader>
        <Facts
          items={[
            { value: all.documents.length, label: "documents in the company" },
            { value: restricted, label: "restricted to groups" },
            {
              value: chunks,
              label: notIndexed
                ? `chunks indexed (${notIndexed} ${notIndexed === 1 ? "document" : "documents"} not yet)`
                : "chunks indexed",
            },
            { value: `${mine.size}/${all.documents.length}`, label: "readable by you" },
          ]}
        />
        <UploadForm csrfToken={me.csrf_token} tenantName={me.tenant.name} groups={groups.groups} />
        <Table
          head={["Document", "Type", "Who can read it", "Indexed", "You", ""]}
          widths={["auto", "72px", "240px", "96px", "104px", "88px"]}
        >
          {all.documents.map((doc) => (
            <tr key={doc.id} className={rowClass}>
              <td className={cellClass}>
                <DocumentTitle doc={doc} />
              </td>
              <td className={`${cellClass} font-mono text-[11px] text-muted`}>{fileType(doc.mime_type)}</td>
              <td className={cellClass}>
                <AccessChip access={doc.access} />
              </td>
              <td className={`${cellClass} font-mono text-[11px] whitespace-nowrap text-muted`}>
                {doc.chunk_count === 0 ? (
                  <Chip>not indexed</Chip>
                ) : (
                  `${doc.chunk_count} ${doc.chunk_count === 1 ? "chunk" : "chunks"}`
                )}
              </td>
              <td className={cellClass}>
                {mine.has(doc.id) ? <Chip tone="accent">can read</Chip> : <Chip>no access</Chip>}
              </td>
              <td className={`${cellClass} text-right`}>
                <ManageAccess doc={doc} groups={groups.groups} csrfToken={me.csrf_token} />
              </td>
            </tr>
          ))}
        </Table>
        {(all.next_cursor || page) && (
          <nav aria-label="Pages" className="mt-3 flex justify-end gap-3 text-[13px]">
            {page && (
              <Link href="/vault?view=company" className="text-muted hover:text-ink">
                First page
              </Link>
            )}
            {all.next_cursor && (
              <Link
                href={`/vault?view=company&cursor=${encodeURIComponent(all.next_cursor)}`}
                className="text-accent hover:underline"
              >
                Next page
              </Link>
            )}
          </nav>
        )}
      </div>
    );
  }

  const viaGroups = readable.documents.filter((d) => d.access.visibility === "groups");
  const shared = readable.documents.filter((d) => d.access.visibility === "tenant");
  return (
    <div className="mx-auto max-w-[1080px]">
      <PageHeader title="Document Vault" actions={tabs}>
        The {readable.documents.length} documents you can read. Everything else at{" "}
        {me.tenant.name} is filtered out by the database before it can be listed, searched or
        shown to a model.
      </PageHeader>
      <Facts
        items={[
          { value: readable.documents.length, label: "readable by you" },
          { value: shared.length, label: "shared with everyone" },
          {
            value: viaGroups.length,
            label: me.groups.length ? `through ${me.groups.map((g) => g.name).join(", ")}` : "through groups (none)",
          },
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
    </div>
  );
}

function Tab({ href, active, children }: { href: string; active: boolean; children: React.ReactNode }) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={`rounded-md px-3 py-1.5 ${active ? "bg-side font-medium text-ink" : "text-muted hover:text-ink"}`}
    >
      {children}
    </Link>
  );
}

function DocumentRows({ documents }: { documents: DocumentItem[] }) {
  return (
    <Table head={["Document", "Type", "Access", "Size"]} widths={["auto", "72px", "260px", "110px"]}>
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
