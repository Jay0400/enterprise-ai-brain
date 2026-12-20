"use client";

import { useEffect, useRef, useState, useTransition } from "react";

import { ChevronIcon } from "@/components/icons";
import type { PersonaTenant } from "@/lib/types";

import { signInAsPersona } from "../login/actions";

/**
 * Demo-mode helper: sign in as any seeded person in one click. Each choice runs the real
 * POST /api/auth/login on the server (same checks, same audit row); the password never
 * reaches the browser.
 */
export function SwitchUser({ tenants, current }: { tenants: PersonaTenant[]; current: string }) {
  const [open, setOpen] = useState(false);
  const [pending, startTransition] = useTransition();
  const [target, setTarget] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const root = useRef<HTMLDivElement>(null);
  // The signed-in person's company first.
  const ordered = [...tenants].sort(
    (a, b) =>
      Number(b.personas.some((p) => p.email === current)) -
      Number(a.personas.some((p) => p.email === current)),
  );

  useEffect(() => {
    if (!open) return;
    function onPointer(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  function choose(email: string) {
    setTarget(email);
    setError(null);
    startTransition(async () => {
      const result = await signInAsPersona(email);
      // On success the action redirects; we only get here on failure.
      if (result?.error) setError(result.error);
      setTarget(null);
    });
  }

  return (
    <div ref={root} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="dialog"
        className="flex h-8 items-center gap-1.5 rounded-md border border-hairline px-2.5 text-[13px] hover:border-faint"
      >
        Switch Demo User
        <ChevronIcon className={open ? "rotate-180 text-muted" : "text-muted"} />
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Switch demo user"
          className="absolute right-0 z-20 mt-2 w-[380px] rounded-lg border border-hairline bg-canvas"
        >
          <p className="border-b border-hairline px-4 py-3 text-[12px] leading-5 text-muted">
            Seeded accounts (demo mode only). Choosing one performs a real sign-in.
          </p>
          {error && (
            <p role="alert" className="border-b border-hairline bg-alert-wash px-4 py-2 text-[12px] text-alert">
              {error}
            </p>
          )}
          <div className="max-h-[60dvh] overflow-y-auto py-1">
            {ordered.map((tenant) => (
              <section key={tenant.slug} className="py-1">
                <h3 className="px-4 pt-2 pb-1 text-[11px] font-medium tracking-wide text-faint uppercase">
                  {tenant.name}
                </h3>
                <ul>
                  {tenant.personas.map((p) => {
                    const isCurrent = p.email === current;
                    return (
                      <li key={p.email}>
                        <button
                          type="button"
                          disabled={pending || isCurrent}
                          onClick={() => choose(p.email)}
                          className="flex w-full items-center gap-3 px-4 py-2 text-left hover:bg-wash disabled:cursor-default disabled:hover:bg-transparent"
                        >
                          <span className="min-w-0 flex-1">
                            <span className="block truncate text-[13px]">
                              {p.name}
                              {isCurrent && <span className="ml-2 text-[11px] text-accent">current</span>}
                            </span>
                            <span className="block truncate font-mono text-[11px] text-faint">
                              {p.groups.length ? p.groups.map((g) => g.slug).join(" · ") : "no groups"}
                            </span>
                          </span>
                          <span className="shrink-0 rounded border border-hairline px-1.5 py-px font-mono text-[11px] text-muted">
                            {p.role}
                          </span>
                          {target === p.email && (
                            <span className="shrink-0 text-[11px] text-faint">signing in…</span>
                          )}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </section>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
