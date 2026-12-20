"use client";

import { useState, useTransition } from "react";

import type { Persona, PersonaTenant } from "@/lib/types";

import { signInAsPersona } from "./actions";

export function PersonaPicker({ tenants }: { tenants: PersonaTenant[] }) {
  const [pending, startTransition] = useTransition();
  const [active, setActive] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function pick(persona: Persona) {
    setActive(persona.email);
    setError(null);
    startTransition(async () => {
      const result = await signInAsPersona(persona.email);
      if (result?.error) {
        setError(result.error);
        setActive(null);
      }
    });
  }

  return (
    <div>
      {error && (
        <p
          role="alert"
          className="mb-4 rounded-lg border border-alert/25 bg-alert-wash px-4 py-2.5 text-[13px] text-alert"
        >
          {error}
        </p>
      )}
      <div className="grid gap-5">
        {tenants.map((tenant) => (
          <section key={tenant.slug} className="overflow-hidden rounded-xl border border-hairline bg-panel">
            <header className="flex items-end justify-between gap-4 border-b border-hairline px-5 pt-5 pb-4">
              <div>
                <p className="font-mono text-[11px] text-faint">{tenant.slug}</p>
                <h3 className="mt-1 text-[20px] font-medium tracking-[-0.01em]">{tenant.name}</h3>
              </div>
              <p className="text-right font-mono text-[11px] leading-5 whitespace-nowrap text-muted">
                {tenant.documents} documents
                <br />
                {tenant.groups} groups
              </p>
            </header>
            <ul>
              {tenant.personas.map((persona) => (
                <li key={persona.email} className="border-b border-hairline last:border-b-0">
                  <PersonaRow
                    persona={persona}
                    total={tenant.documents}
                    busy={pending}
                    loading={pending && active === persona.email}
                    onPick={() => pick(persona)}
                  />
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}

function initials(name: string): string {
  return name
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

function PersonaRow({
  persona,
  total,
  busy,
  loading,
  onPick,
}: {
  persona: Persona;
  total: number;
  busy: boolean;
  loading: boolean;
  onPick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onPick}
      disabled={busy}
      aria-label={`Sign in as ${persona.name}, ${persona.role}`}
      className="group grid w-full grid-cols-[40px_minmax(0,1fr)_auto] items-start gap-x-4 px-5 py-4 text-left transition-colors hover:bg-wash disabled:cursor-wait"
    >
      <span
        aria-hidden
        className={[
          "flex size-10 items-center justify-center font-mono text-[12px]",
          persona.role === "employee"
            ? "border border-hairline bg-canvas text-ink"
            : "bg-ink text-canvas",
        ].join(" ")}
      >
        {initials(persona.name)}
      </span>

      <span className="min-w-0">
        <span className="flex flex-wrap items-baseline gap-x-2.5">
          <span className="text-[15px] font-medium">{persona.name}</span>
          <span className="font-mono text-[11px] text-muted">{persona.role}</span>
        </span>
        <span className="mt-0.5 block text-[13px] leading-5 text-muted">{persona.note}</span>
        <span className="mt-2 flex flex-wrap gap-1.5">
          {persona.groups.length ? (
            persona.groups.map((g) => (
              <span
                key={g.slug}
                className="border border-hairline px-1.5 py-px font-mono text-[11px] text-ink"
              >
                {g.slug}
              </span>
            ))
          ) : (
            <span className="font-mono text-[11px] text-faint">no groups</span>
          )}
        </span>
        <AccessStrip strip={persona.strip} />
      </span>

      <span className="flex flex-col items-end">
        <span className="font-mono text-[22px] leading-none tracking-[-0.02em]">
          {persona.readable}
          <span className="text-[13px] text-faint">/{total}</span>
        </span>
        <span className="mt-1 text-[11px] text-muted">can read</span>
        <span
          className={[
            "mt-3 font-mono text-[11px] transition-colors",
            loading ? "text-ink" : "text-faint group-hover:text-ink",
          ].join(" ")}
        >
          {loading ? "signing in…" : "sign in →"}
        </span>
      </span>
    </button>
  );
}

/** One cell per company document: green = this person can read it. Shared documents first. */
function AccessStrip({ strip }: { strip: boolean[] }) {
  return (
    <span aria-hidden className="mt-3 flex h-2 w-full max-w-[320px] gap-px">
      {strip.map((readable, i) => (
        <span key={i} className={`h-full flex-1 ${readable ? "bg-access" : "bg-closed"}`} />
      ))}
    </span>
  );
}
