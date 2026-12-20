"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";

import { Drawer } from "@/components/drawer";
import { ImpactView } from "@/components/impact";
import { send } from "@/lib/client-api";
import type { AdminGroup, AdminUser, Impact, Role } from "@/lib/types";

const ROLES: Role[] = ["employee", "admin", "auditor"];
const input =
  "h-8 w-full rounded-md border border-hairline bg-canvas px-2.5 text-[13px] outline-none focus:border-accent";

function GroupPicker({
  groups,
  chosen,
  onToggle,
}: {
  groups: AdminGroup[];
  chosen: string[];
  onToggle: (slug: string) => void;
}) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {groups.map((g) => {
        const on = chosen.includes(g.slug);
        return (
          <button
            key={g.slug}
            type="button"
            aria-pressed={on}
            onClick={() => onToggle(g.slug)}
            className={`rounded-full border px-2.5 py-1 text-[12px] ${
              on ? "border-accent bg-accent-wash text-accent" : "border-hairline text-muted hover:text-ink"
            }`}
          >
            {g.name}
          </button>
        );
      })}
    </div>
  );
}

function toggle(list: string[], slug: string): string[] {
  return list.includes(slug) ? list.filter((s) => s !== slug) : [...list, slug];
}

// ---- edit a person ------------------------------------------------------------------------------

export function EditUser({
  user,
  groups,
  csrfToken,
  isSelf,
}: {
  user: AdminUser;
  groups: AdminGroup[];
  csrfToken: string;
  isSelf: boolean;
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
        Edit
      </button>
      {open && <EditDrawer user={user} groups={groups} csrfToken={csrfToken} isSelf={isSelf} onClose={close} />}
    </>
  );
}

function EditDrawer({
  user,
  groups,
  csrfToken,
  isSelf,
  onClose,
}: {
  user: AdminUser;
  groups: AdminGroup[];
  csrfToken: string;
  isSelf: boolean;
  onClose: () => void;
}) {
  const router = useRouter();
  const [role, setRole] = useState<Role>(user.role);
  const [chosen, setChosen] = useState<string[]>(user.groups.map((g) => g.slug));
  const [active, setActive] = useState(user.is_active);
  const [impact, setImpact] = useState<{ value: Impact; applied: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function edit(next: () => void) {
    next();
    setImpact(null);
    setError(null);
  }

  async function simulate() {
    setBusy(true);
    const result = await send<Impact>("POST", "/api/admin/acl/preview", csrfToken, {
      change: "user",
      user_id: user.id,
      groups: [...chosen].sort(),
      is_active: active,
    });
    setBusy(false);
    if (result.ok) setImpact({ value: result.data, applied: false });
    else setError(result.message);
  }

  async function save() {
    setBusy(true);
    const result = await send<{ impact: Impact; audit_id: number | null }>(
      "PATCH",
      `/api/admin/users/${user.id}`,
      csrfToken,
      { role, groups: [...chosen].sort(), is_active: active },
    );
    setBusy(false);
    if (!result.ok) return setError(result.message);
    setImpact({ value: result.data.impact, applied: true });
    router.refresh();
  }

  return (
    <Drawer
      title={user.name}
      subtitle={user.email}
      onClose={onClose}
      footer={
        <div className="flex justify-end gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={simulate}
            className="h-8 rounded-md border border-hairline px-3 text-[13px] hover:border-faint disabled:opacity-40"
          >
            Simulate blast radius
          </button>
          <button
            type="button"
            disabled={busy || impact === null || impact.applied}
            onClick={save}
            title={impact === null ? "Simulate first, so you see what changes" : undefined}
            className="h-8 rounded-md bg-accent px-3 text-[13px] font-medium text-white hover:bg-accent/90 disabled:opacity-40"
          >
            Save
          </button>
        </div>
      }
    >
      <div className="space-y-4 text-[13px]">
        <label className="block">
          <span className="mb-1 block text-[11px] font-medium tracking-wide text-faint uppercase">Role</span>
          <select
            value={role}
            disabled={isSelf}
            onChange={(e) => edit(() => setRole(e.target.value as Role))}
            className={input}
          >
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
          <span className="mt-1 block text-[12px] text-muted">
            {isSelf
              ? "You cannot change your own role."
              : "Roles decide which pages someone can use. They never widen what a person can read: only groups do."}
          </span>
        </label>
        <div>
          <span className="mb-1.5 block text-[11px] font-medium tracking-wide text-faint uppercase">Groups</span>
          <GroupPicker groups={groups} chosen={chosen} onToggle={(s) => edit(() => setChosen((c) => toggle(c, s)))} />
        </div>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={active}
            disabled={isSelf}
            onChange={(e) => edit(() => setActive(e.target.checked))}
          />
          Active (unchecked: signed out now and blocked from signing in)
        </label>
      </div>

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
            Simulate to see which documents {user.name.split(" ")[0]} would gain or lose. Nothing changes until you
            save.
          </p>
        )}
      </section>
    </Drawer>
  );
}

// ---- create a person ----------------------------------------------------------------------------

export function CreateUser({ csrfToken, groups }: { csrfToken: string; groups: AdminGroup[] }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="h-8 rounded-md bg-accent px-3.5 text-[13px] font-medium text-white hover:bg-accent/90"
      >
        Add person
      </button>
      {open && <CreateDrawer csrfToken={csrfToken} groups={groups} onClose={close} />}
    </>
  );
}

function CreateDrawer({ csrfToken, groups, onClose }: { csrfToken: string; groups: AdminGroup[]; onClose: () => void }) {
  const router = useRouter();
  const [form, setForm] = useState({ email: "", name: "", password: "", role: "employee" as Role });
  const [chosen, setChosen] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const valid = form.email.includes("@") && form.name.trim() && form.password.length >= 12;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    const result = await send<{ id: number }>("POST", "/api/admin/users", csrfToken, { ...form, groups: chosen });
    setBusy(false);
    if (!result.ok) return setError(result.message);
    onClose();
    router.refresh();
  }

  return (
    <Drawer title="Add a person" subtitle="They can sign in straight away with this password" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3 text-[13px]">
        {(["email", "name", "password"] as const).map((field) => (
          <label key={field} className="block">
            <span className="mb-1 block text-[11px] font-medium tracking-wide text-faint uppercase">{field}</span>
            <input
              type={field === "password" ? "password" : field === "email" ? "email" : "text"}
              autoComplete={field === "password" ? "new-password" : "off"}
              value={form[field]}
              onChange={(e) => setForm({ ...form, [field]: e.target.value })}
              className={input}
            />
          </label>
        ))}
        <p className="text-[12px] text-muted">Passwords need at least 12 characters.</p>
        <label className="block">
          <span className="mb-1 block text-[11px] font-medium tracking-wide text-faint uppercase">Role</span>
          <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })} className={input}>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </label>
        <div>
          <span className="mb-1.5 block text-[11px] font-medium tracking-wide text-faint uppercase">Groups</span>
          <GroupPicker groups={groups} chosen={chosen} onToggle={(s) => setChosen((c) => toggle(c, s))} />
        </div>
        {error && (
          <p role="alert" className="text-[12px] text-alert">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={busy || !valid}
          className="h-8 rounded-md bg-accent px-3.5 text-[13px] font-medium text-white hover:bg-accent/90 disabled:opacity-40"
        >
          Create
        </button>
      </form>
    </Drawer>
  );
}

// ---- create a group -----------------------------------------------------------------------------

export function CreateGroup({ csrfToken }: { csrfToken: string }) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [kind, setKind] = useState<"department" | "project">("project");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    const result = await send<{ slug: string }>("POST", "/api/admin/groups", csrfToken, { name: name.trim(), kind });
    setBusy(false);
    if (!result.ok) return setError(result.message);
    setName("");
    setError(null);
    router.refresh();
  }

  return (
    <form onSubmit={submit} className="mt-3 flex flex-wrap items-center gap-2 text-[13px]">
      <label htmlFor="group-name" className="sr-only">
        New group name
      </label>
      <input
        id="group-name"
        value={name}
        maxLength={60}
        onChange={(e) => setName(e.target.value)}
        placeholder="New group name"
        className={`${input} max-w-[260px]`}
      />
      <label htmlFor="group-kind" className="sr-only">
        Kind
      </label>
      <select
        id="group-kind"
        value={kind}
        onChange={(e) => setKind(e.target.value as "department" | "project")}
        className={`${input} max-w-[140px]`}
      >
        <option value="project">project</option>
        <option value="department">department</option>
      </select>
      <button
        type="submit"
        disabled={busy || !name.trim()}
        className="h-8 rounded-md border border-hairline px-3 hover:border-faint disabled:opacity-40"
      >
        Create group
      </button>
      {error && (
        <span role="alert" className="text-[12px] text-alert">
          {error}
        </span>
      )}
    </form>
  );
}
