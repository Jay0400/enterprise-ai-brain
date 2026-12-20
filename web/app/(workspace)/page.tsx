import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/ui";
import { apiGet, requireMe } from "@/lib/api";
import type { DocumentItem } from "@/lib/types";

import { SearchWorkspace } from "./search-workspace";

export const metadata: Metadata = { title: "Search" };

export default function SearchPage() {
  return (
    <Suspense fallback={<PageSkeleton title="Search" />}>
      <Search />
    </Suspense>
  );
}

async function Search() {
  const me = await requireMe();
  const { documents } = await apiGet<{ documents: DocumentItem[] }>("/api/documents");

  // Starter questions name real documents this person can read: company-wide ones first.
  const starters = [...documents]
    .sort((a, b) =>
      a.access.visibility === b.access.visibility
        ? a.title.localeCompare(b.title)
        : a.access.visibility === "tenant"
          ? -1
          : 1,
    )
    .slice(0, 4)
    .map((d) => `Summarize the ${d.title}`);
  const viaGroups = documents.filter((d) => d.access.visibility === "groups").length;

  return (
    <SearchWorkspace
      csrfToken={me.csrf_token}
      firstName={me.name.split(" ")[0] ?? me.name}
      tenantName={me.tenant.name}
      readable={documents.length}
      viaGroups={viaGroups}
      groups={me.groups.map((g) => g.slug)}
      starters={starters}
    />
  );
}
