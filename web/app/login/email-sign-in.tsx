"use client";

import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";

import type { ApiError } from "@/lib/types";

async function readError(response: Response): Promise<string> {
  if (response.status === 401) {
    const body = (await response.json().catch(() => null)) as ApiError | null;
    return body?.error.message ?? "Incorrect email or password.";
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
    "h-10 w-full border border-hairline bg-panel px-3 text-[14px] outline-none placeholder:text-faint focus:border-ink";

  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
      <label htmlFor={ids.email} className="sr-only">
        Email
      </label>
      <input
        id={ids.email}
        type="email"
        autoComplete="username"
        placeholder="Email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        className={input}
      />
      <label htmlFor={ids.password} className="sr-only">
        Password
      </label>
      <input
        id={ids.password}
        type="password"
        autoComplete="current-password"
        placeholder="Password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        className={input}
      />
      <button
        type="submit"
        disabled={pending || !email || !password}
        className="h-10 bg-ink px-5 text-[13px] font-medium text-canvas transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-35"
      >
        {pending ? "Signing in…" : "Sign in"}
      </button>
      {error && (
        <p role="alert" className="text-[13px] text-alert sm:col-span-3">
          {error}
        </p>
      )}
    </form>
  );
}
