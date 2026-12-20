import type { Impact, UserImpact } from "@/lib/types";

/**
 * The Blast-Radius Simulator's result: who would gain or lose which documents, and how many
 * searchable chunks that is. Computed by the API from the live access tables (a dry run), so
 * the numbers are what the change would really do.
 */
export function ImpactView({ impact, applied }: { impact: Impact; applied?: boolean }) {
  if (impact.unchanged) {
    return (
      <p className="rounded-lg border border-hairline bg-side px-3 py-2.5 text-[13px] text-muted">
        Nobody gains or loses access{applied ? "." : " with this change."}
      </p>
    );
  }
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 overflow-hidden rounded-lg border border-hairline">
        <Stat
          label={applied ? "Unlocked" : "Would unlock"}
          people={impact.users_gaining.length}
          documents={impact.documents_unlocked.length}
          chunks={impact.chunks_unlocked}
        />
        <Stat
          label={applied ? "Revoked" : "Would revoke"}
          people={impact.users_losing.length}
          documents={impact.documents_revoked.length}
          chunks={impact.chunks_revoked}
          tone="alert"
          last
        />
      </div>
      <People title="Gain access" users={impact.users_gaining} />
      <People title="Lose access" users={impact.users_losing} />
    </div>
  );
}

function Stat({
  label,
  people,
  documents,
  chunks,
  tone,
  last,
}: {
  label: string;
  people: number;
  documents: number;
  chunks: number;
  tone?: "alert";
  last?: boolean;
}) {
  return (
    <div className={`px-3 py-2.5 ${last ? "" : "border-r border-hairline"}`}>
      <div className={`text-[11px] font-medium tracking-wide uppercase ${tone ? "text-alert" : "text-accent"}`}>
        {label}
      </div>
      <div className="mt-1 font-mono text-[13px] tabular-nums">
        {people} {people === 1 ? "person" : "people"}
      </div>
      <div className="font-mono text-[12px] text-muted tabular-nums">
        {documents} {documents === 1 ? "document" : "documents"} · {chunks.toLocaleString("en-US")}{" "}
        {chunks === 1 ? "chunk" : "chunks"}
      </div>
    </div>
  );
}

function People({ title, users }: { title: string; users: UserImpact[] }) {
  if (users.length === 0) return null;
  return (
    <section>
      <h4 className="mb-1 text-[11px] font-medium tracking-wide text-faint uppercase">
        {title} ({users.length})
      </h4>
      <ul className="divide-y divide-hairline rounded-lg border border-hairline">
        {users.map((u) => (
          <li key={u.id} className="px-3 py-2 text-[12px]">
            <div className="flex items-baseline justify-between gap-2">
              <span className="truncate font-medium">{u.name}</span>
              <span className="shrink-0 font-mono text-faint tabular-nums">{u.chunks} chunks</span>
            </div>
            <div className="truncate text-muted" title={u.documents.map((d) => d.title).join(", ")}>
              {u.documents.map((d) => d.title).join(", ")}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
