"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

/** Signs out (revoking the session in the database) and returns to /login. */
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
      className="h-8 rounded-md px-2.5 text-[13px] text-muted hover:bg-wash hover:text-ink disabled:opacity-50"
    >
      {pending ? "Signing out…" : failed ? "Sign-out failed: retry" : "Sign out"}
    </button>
  );
}
