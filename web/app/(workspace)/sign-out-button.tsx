"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

/** Signs out (revoking the session in the database) and returns to the person picker. */
export function SignOutButton({ csrfToken }: { csrfToken: string }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function signOut() {
    setPending(true);
    setFailed(false);
    try {
      const response = await fetch("/api/auth/logout", {
        method: "POST",
        headers: { "X-CSRF-Token": csrfToken },
        signal: AbortSignal.timeout(10_000),
      });
      // 401 means the session had already ended: the outcome the user wanted.
      if (response.status === 204 || response.status === 401) {
        router.replace("/login");
        router.refresh();
        return;
      }
      setFailed(true);
    } catch {
      setFailed(true);
    }
    setPending(false);
  }

  return (
    <button
      type="button"
      onClick={signOut}
      disabled={pending}
      className="mt-4 flex h-9 w-full items-center justify-between border border-rail-line px-3 text-[13px] transition-colors hover:border-rail-text/60 disabled:opacity-50"
    >
      <span>{pending ? "Signing out…" : failed ? "Sign-out failed: retry" : "Switch person"}</span>
      <span aria-hidden className="font-mono text-[12px] text-rail-muted">
        ↩
      </span>
    </button>
  );
}
