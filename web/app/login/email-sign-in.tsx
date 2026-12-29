"use client";

import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";

import type { ApiError } from "@/lib/types";

async function readError(response: Response): Promise<string> {
  if (response.status === 401 || response.status === 429) {
    const body = (await response.json().catch(() => null)) as ApiError | null;
    const fallback =
      response.status === 429
        ? "Too many failed sign-in attempts. Try again later."
        : "Incorrect email or password.";
    return body?.error.message ?? fallback;
  }
  if (response.status === 422) return "Enter a valid email address and a password.";
  if (response.status >= 500) return "The server could not sign you in. Try again shortly.";
  return "Sign-in failed. Try again.";
}

/** Plain email + password sign-in against the real login endpoint (through the /api proxy). */
export function EmailSignIn() {
  const router = useRouter();
  const ids = { email: useId(), password: useId() };
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), password }),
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
    setPending(false);
  }

  const input =
    "h-10 w-full rounded-md border border-hairline bg-canvas px-3 text-[14px] outline-none placeholder:text-faint focus:border-accent focus:ring-2 focus:ring-accent/15";
  const label = "mb-1.5 block text-[13px] font-medium";

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      <div>
        <label htmlFor={ids.email} className={label}>
          Email
        </label>
        <input
          id={ids.email}
          type="email"
          autoComplete="username"
          placeholder="you@company.example"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className={input}
        />
      </div>
      <div>
        <label htmlFor={ids.password} className={label}>
          Password
        </label>
        <input
          id={ids.password}
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className={input}
        />
      </div>
      {error && (
        <p role="alert" className="text-[13px] text-alert">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={pending || !email || !password}
        className="h-10 w-full rounded-md bg-accent text-[13px] font-medium text-white hover:bg-accent/90 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {pending ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}
