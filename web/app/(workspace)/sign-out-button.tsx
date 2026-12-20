"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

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
      title={failed ? "Sign-out failed. Try again." : undefined}
      className={[
        "h-7 rounded-sm border px-2.5 text-[12px] transition-colors disabled:opacity-50",
        failed
          ? "border-alert/40 text-alert hover:bg-alert-wash"
          : "border-hairline hover:border-ink",
      ].join(" ")}
    >
      {pending ? "Signing out…" : failed ? "Retry sign out" : "Sign out"}
    </button>
  );
}
