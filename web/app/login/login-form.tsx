"use client";

import { useRouter } from "next/navigation";
import { useId, useRef, useState, type FormEvent } from "react";

import type { ApiError, DemoTenant } from "@/lib/types";

type Props = {
  // Present only under `npm run dev`; null in production builds.
  demo: { tenants: DemoTenant[]; password: string | null } | null;
};

async function readError(response: Response): Promise<string> {
  if (response.status === 401) {
    const body = (await response.json().catch(() => null)) as ApiError | null;
    return body?.error.message ?? "Incorrect email or password.";
  }
  if (response.status === 422) return "Enter a valid email address and a password.";
  if (response.status >= 500) return "The server could not sign you in. Try again shortly.";
  return "Sign-in failed. Try again.";
}

export function LoginForm({ demo }: Props) {
  const router = useRouter();
  const ids = { email: useId(), password: useId(), error: useId() };
  const passwordRef = useRef<HTMLInputElement>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<string | null>(null); // email being signed in

  async function signIn(asEmail: string, asPassword: string) {
    setPending(asEmail);
    setError(null);
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: asEmail, password: asPassword }),
        signal: AbortSignal.timeout(15_000),
      });
      if (response.status === 204) {
        router.replace("/");
        router.refresh();
        return;
      }
      setError(await readError(response));
    } catch {
      setError("Cannot reach the server. Check that the API is running.");
    }
    setPending(null);
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void signIn(email.trim(), password);
  }

  function pickDemoAccount(accountEmail: string) {
    if (demo?.password) {
      setEmail(accountEmail);
      setPassword("");
      void signIn(accountEmail, demo.password);
    } else {
      // No demo password configured: fill the email and let the user type the password.
      setEmail(accountEmail);
      passwordRef.current?.focus();
    }
  }

  const busy = pending !== null;

  return (
    <div className="w-full max-w-[380px]">
      <form
        onSubmit={onSubmit}
        noValidate
        aria-describedby={error ? ids.error : undefined}
        className="border border-hairline bg-panel"
      >
        <div className="border-b border-hairline px-6 pt-6 pb-5">
          <p className="font-mono text-[11px] tracking-wide text-muted">ENTERPRISE AI BRAIN</p>
          <h1 className="mt-2 text-[19px] font-medium tracking-[-0.01em]">Sign in</h1>
          <p className="mt-1 text-[13px] leading-5 text-muted">
            Answers come only from documents your groups can read.
          </p>
        </div>

        <div className="space-y-4 px-6 py-5">
          <div>
            <label htmlFor={ids.email} className="block text-[12px] font-medium text-muted">
              Email
            </label>
            <input
              id={ids.email}
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1.5 h-9 w-full rounded-sm border border-hairline bg-panel px-2.5 text-[14px] outline-none placeholder:text-muted/60 focus:border-ink"
              placeholder="name@company.example"
            />
          </div>
          <div>
            <label htmlFor={ids.password} className="block text-[12px] font-medium text-muted">
              Password
            </label>
            <input
              id={ids.password}
              ref={passwordRef}
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1.5 h-9 w-full rounded-sm border border-hairline bg-panel px-2.5 text-[14px] outline-none focus:border-ink"
            />
          </div>

          {error && (
            <p
              id={ids.error}
              role="alert"
              className="rounded-sm border border-alert/20 bg-alert-wash px-2.5 py-2 text-[13px] text-alert"
            >
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={busy || !email || !password}
            className="h-9 w-full rounded-sm bg-ink text-[13px] font-medium text-panel transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {pending === email.trim() && busy ? "Signing in…" : "Sign in"}
          </button>
        </div>
      </form>

      {demo && <DemoAccounts demo={demo} busy={busy} pending={pending} onPick={pickDemoAccount} />}
    </div>
  );
}

function DemoAccounts({
  demo,
  busy,
  pending,
  onPick,
}: {
  demo: NonNullable<Props["demo"]>;
  busy: boolean;
  pending: string | null;
  onPick: (email: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  return (
    <section className="mt-3 border border-hairline bg-panel">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((v) => !v)}
        className="flex h-10 w-full items-center justify-between px-4 text-left hover:bg-wash"
      >
        <span className="text-[13px] font-medium">Seeded demo accounts</span>
        <span className="flex items-center gap-3">
          <span className="rounded-sm border border-hairline px-1.5 font-mono text-[10px] leading-4 text-muted">
            DEV ONLY
          </span>
          <span aria-hidden className="font-mono text-[12px] text-muted">
            {open ? "−" : "+"}
          </span>
        </span>
      </button>

      {open && (
        <div id={panelId} className="border-t border-hairline">
          <p className="px-4 py-2.5 text-[12px] leading-5 text-muted">
            {demo.password
              ? "Click an account to sign in as that user."
              : "Click an account to fill its email. Set DEMO_USER_PASSWORD in web/.env.local for one-click sign-in."}
          </p>
          {demo.tenants.map((tenant) => (
            <div key={tenant.slug} className="border-t border-hairline">
              <div className="flex items-baseline justify-between bg-canvas/60 px-4 py-1.5">
                <span className="text-[12px] font-medium">{tenant.name}</span>
                <span className="font-mono text-[11px] text-muted">{tenant.slug}</span>
              </div>
              <ul>
                {tenant.accounts.map((account) => (
                  <li key={account.email} className="border-t border-hairline first:border-t-0">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onPick(account.email)}
                      className="grid w-full grid-cols-[1fr_auto] items-center gap-x-3 px-4 py-2 text-left hover:bg-wash disabled:cursor-wait disabled:opacity-60"
                    >
                      <span className="min-w-0">
                        <span className="block truncate text-[13px]">
                          {account.name}
                          {pending === account.email && (
                            <span className="ml-2 text-[12px] text-muted">signing in…</span>
                          )}
                        </span>
                        <span className="block truncate font-mono text-[11px] text-muted">
                          {account.email}
                        </span>
                      </span>
                      <span className="text-right">
                        <span className="block font-mono text-[11px]">{account.role}</span>
                        <span className="block font-mono text-[10px] text-muted">
                          {account.groups.length ? account.groups.join(" · ") : "no groups"}
                        </span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
