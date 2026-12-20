"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";

import { Drawer } from "@/components/drawer";
import { ImpactView } from "@/components/impact";
import { send } from "@/lib/client-api";
import type { AdminDocumentItem, GroupItem, Impact } from "@/lib/types";

type Visibility = "tenant" | "groups";

/**
 * Admin control for one document: change who can read it, or delete it. "Simulate" calls the
 * Blast-Radius Simulator (POST /api/admin/acl/preview), a dry run that lists who would gain or
 * lose access; "Apply" makes the change (PATCH .../access), which takes effect on the next search.
 */
export function ManageAccess({
  doc,
  groups,
  csrfToken,
}: {
  doc: AdminDocumentItem;
  groups: GroupItem[];
  csrfToken: string;
}) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="rounded-md border border-hairline px-2 py-1 text-[12px] text-muted hover:border-faint hover:text-ink"
      >
        Manage
      </button>
      {open && <AccessDrawer doc={doc} groups={groups} csrfToken={csrfToken} onClose={close} />}
    </>
  );
}

function AccessDrawer({
  doc,
  groups,
  csrfToken,
  onClose,
}: {
  doc: AdminDocumentItem;
  groups: GroupItem[];
  csrfToken: string;
  onClose: () => void;
}) {
  const router = useRouter();
  const [visibility, setVisibility] = useState<Visibility>(doc.access.visibility);
  const [chosen, setChosen] = useState<string[]>(doc.access.groups.map((g) => g.slug));
  const [impact, setImpact] = useState<{ value: Impact; applied: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const change = { visibility, groups: visibility === "groups" ? [...chosen].sort() : [] };
  const invalid = visibility === "groups" && chosen.length === 0;

  function edit(next: () => void) {
    next();
    setImpact(null); // a stale simulation must not be shown next to a different choice
    setError(null);
  }

  async function simulate() {
    setBusy(true);
    const result = await send<Impact>("POST", "/api/admin/acl/preview", csrfToken, {
      change: "document_access",
      document_id: doc.id,
      ...change,
    });
    setBusy(false);
    if (result.ok) setImpact({ value: result.data, applied: false });
    else setError(result.message);
  }

  async function apply() {
    setBusy(true);
    const result = await send<{ impact: Impact; audit_id: number | null }>(
      "PATCH",
      `/api/admin/documents/${doc.id}/access`,
      csrfToken,
      change,
    );
    setBusy(false);
    if (!result.ok) return setError(result.message);
    setImpact({ value: result.data.impact, applied: true });
    router.refresh();
  }

  async function remove() {
    setBusy(true);
    const result = await send<null>("DELETE", `/api/admin/documents/${doc.id}`, csrfToken);
    setBusy(false);
    if (!result.ok) return setError(result.message);
    onClose();
    router.refresh();
  }

  return (
    <Drawer
      title={doc.title}
      subtitle={`${doc.filename} · ${doc.chunk_count} ${doc.chunk_count === 1 ? "chunk" : "chunks"} indexed`}
      onClose={onClose}
      footer={
        <div className="flex items-center justify-between gap-2">
          {confirmDelete ? (
            <span className="flex items-center gap-2 text-[12px]">
              <span className="text-alert">Delete it and its chunks?</span>
              <button type="button" disabled={busy} onClick={remove} className="font-medium text-alert underline">
                Delete
              </button>
              <button type="button" onClick={() => setConfirmDelete(false)} className="text-muted underline">
                Keep
              </button>
            </span>
          ) : (
            <button type="button" onClick={() => setConfirmDelete(true)} className="text-[12px] text-muted hover:text-alert">
              Delete document…
            </button>
          )}
          <div className="flex gap-2">
            <button
              type="button"
              disabled={busy || invalid}
              onClick={simulate}
              className="h-8 rounded-md border border-hairline px-3 text-[13px] hover:border-faint disabled:opacity-40"
            >
              Simulate blast radius
            </button>
            <button
              type="button"
              disabled={busy || invalid || impact === null || impact.applied}
              onClick={apply}
              title={impact === null ? "Simulate first, so you see who is affected" : undefined}
              className="h-8 rounded-md bg-accent px-3 text-[13px] font-medium text-white hover:bg-accent/90 disabled:opacity-40"
            >
              Apply change
            </button>
          </div>
        </div>
      }
    >
      <fieldset>
        <legend className="mb-2 text-[11px] font-medium tracking-wide text-faint uppercase">Who can read it</legend>
        <div className="space-y-1.5 text-[13px]">
          <label className="flex items-center gap-2">
            <input
              type="radio"
              name="visibility"
              checked={visibility === "tenant"}
              onChange={() => edit(() => setVisibility("tenant"))}
            />
            Everyone in the company
          </label>
          <label className="flex items-center gap-2">
            <input
              type="radio"
              name="visibility"
              checked={visibility === "groups"}
              onChange={() => edit(() => setVisibility("groups"))}
            />
            Only these groups
          </label>
        </div>
        {visibility === "groups" && (
          <div className="mt-2 flex flex-wrap gap-1.5 pl-6">
            {groups.map((g) => {
              const on = chosen.includes(g.slug);
              return (
                <button
                  key={g.slug}
                  type="button"
                  aria-pressed={on}
                  onClick={() =>
                    edit(() => setChosen((c) => (on ? c.filter((s) => s !== g.slug) : [...c, g.slug])))
                  }
                  className={`rounded-full border px-2.5 py-1 text-[12px] ${
                    on ? "border-accent bg-accent-wash text-accent" : "border-hairline text-muted hover:text-ink"
                  }`}
                >
                  {g.name}
                </button>
              );
            })}
          </div>
        )}
        {invalid && <p className="mt-2 pl-6 text-[12px] text-alert">Choose at least one group.</p>}
      </fieldset>

      <section className="mt-5">
        <h3 className="mb-2 text-[11px] font-medium tracking-wide text-faint uppercase">
          Blast radius {impact?.applied ? "(applied, audited)" : "(dry run)"}
        </h3>
        {error && (
          <p role="alert" className="mb-2 text-[12px] text-alert">
            {error}
          </p>
        )}
        {impact ? (
          <ImpactView impact={impact.value} applied={impact.applied} />
        ) : (
          <p className="text-[12px] leading-5 text-muted">
            Simulate the change to see exactly who would gain or lose this document, computed from the live
            access tables. Nothing changes until you apply it; then the very next search follows the new rule,
            and the change is written to the audit ledger.
          </p>
        )}
      </section>
    </Drawer>
  );
}
