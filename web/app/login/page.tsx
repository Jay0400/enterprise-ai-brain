import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { getMe } from "@/lib/api";
import { loadDemoAccounts } from "@/lib/demo-accounts";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center px-4 py-16">
      {/* Reads the session cookie, so it renders per request behind this boundary. */}
      <Suspense fallback={<LoginForm demo={null} />}>
        <SignedOutOnly />
      </Suspense>
    </main>
  );
}

async function SignedOutOnly() {
  if (await getMe()) redirect("/");
  return <LoginForm demo={await loadDemoAccounts()} />;
}
