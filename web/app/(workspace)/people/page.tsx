import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { Chip, Facts, PageHeader, PageSkeleton, Section, Table, cellClass, rowClass } from "@/components/ui";
import { apiGet, requireMe } from "@/lib/api";
import type { AdminGroup, AdminUser, Paged } from "@/lib/types";

import { CreateGroup, CreateUser, EditUser } from "./people-forms";

export const metadata: Metadata = { title: "People & Groups" };

export default function PeoplePage({ searchParams }: PageProps<"/people">) {
  return (
    <Suspense fallback={<PageSkeleton title="People & Groups" />}>
      <People searchParams={searchParams} />
    </Suspense>
  );
}

async function People({ searchParams }: { searchParams: PageProps<"/people">["searchParams"] }) {
  const me = await requireMe();
  if (me.role !== "admin") notFound(); // the API answers 403 anyway
  const { cursor } = await searchParams;
  const page = typeof cursor === "string" ? `&cursor=${encodeURIComponent(cursor)}` : "";
  const [{ users, next_cursor }, { groups }] = await Promise.all([
    apiGet<{ users: AdminUser[] } & Paged>(`/api/admin/users?limit=100${page}`),
    apiGet<{ groups: AdminGroup[] } & Paged>("/api/admin/groups?limit=200"),
  ]);
  const sortedGroups = [...groups].sort((a, b) => a.kind.localeCompare(b.kind) || a.name.localeCompare(b.name));
  const active = users.filter((u) => u.is_active).length;

  return (
    <div className="mx-auto max-w-[1080px]">
      <PageHeader title="People & Groups" actions={<CreateUser csrfToken={me.csrf_token} groups={sortedGroups} />}>
        Who works at {me.tenant.name}, their role, and the groups that decide what they can read. Simulate any
        change first: the Blast-Radius Simulator lists exactly which documents each person would gain or lose.
        Every change is audited and applies to the very next request.
      </PageHeader>
      <Facts
        items={[
          { value: users.length, label: next_cursor ? "people on this page" : "people" },
          { value: active, label: "active" },
          { value: groups.length, label: "groups" },
        ]}
      />

      <Section title="People" count={users.length}>
        <Table head={["Person", "Role", "Groups", "Status", ""]} widths={["auto", "96px", "300px", "96px", "80px"]}>
          {users.map((u) => (
            <tr key={u.id} className={rowClass}>
              <td className={cellClass}>
                <div className="font-medium">
                  {u.name} {u.id === me.user_id && <span className="text-[12px] font-normal text-faint">(you)</span>}
                </div>
                <div className="text-[12px] text-muted">{u.email}</div>
              </td>
              <td className={`${cellClass} text-[13px] capitalize`}>{u.role}</td>
              <td className={cellClass}>
                <div className="flex flex-wrap gap-1">
                  {u.groups.length ? (
                    u.groups.map((g) => <Chip key={g.slug}>{g.name}</Chip>)
                  ) : (
                    <span className="text-[12px] text-faint">company-wide only</span>
                  )}
                </div>
              </td>
              <td className={cellClass}>
                {u.is_active ? <Chip tone="accent">active</Chip> : <Chip>deactivated</Chip>}
              </td>
              <td className={`${cellClass} text-right`}>
                <EditUser user={u} groups={sortedGroups} csrfToken={me.csrf_token} isSelf={u.id === me.user_id} />
              </td>
            </tr>
          ))}
        </Table>
        {(next_cursor || page) && (
          <nav aria-label="Pages" className="mt-3 flex justify-end gap-3 text-[13px]">
            {page && (
              <Link href="/people" className="text-muted hover:text-ink">
                First page
              </Link>
            )}
            {next_cursor && (
              <Link href={`/people?cursor=${encodeURIComponent(next_cursor)}`} className="text-accent hover:underline">
                Next page
              </Link>
            )}
          </nav>
        )}
      </Section>

      <Section title="Groups" count={groups.length}>
        <Table head={["Group", "Kind", "Members", "Documents"]} widths={["auto", "120px", "100px", "100px"]}>
          {sortedGroups.map((g) => (
            <tr key={g.id} className={rowClass}>
              <td className={cellClass}>
                <span className="font-medium">{g.name}</span>{" "}
                <span className="font-mono text-[11px] text-faint">{g.slug}</span>
              </td>
              <td className={`${cellClass} text-[13px] capitalize`}>{g.kind}</td>
              <td className={`${cellClass} font-mono text-[12px] tabular-nums`}>{g.members}</td>
              <td className={`${cellClass} font-mono text-[12px] tabular-nums`}>{g.documents}</td>
            </tr>
          ))}
        </Table>
        <CreateGroup csrfToken={me.csrf_token} />
      </Section>
    </div>
  );
}
