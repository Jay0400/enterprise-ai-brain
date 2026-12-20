import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { getMe } from "@/lib/api";
import { loadPersonas } from "@/lib/demo-accounts";

import { EmailSignIn } from "./email-sign-in";
import { PersonaPicker } from "./persona-picker";

export const metadata: Metadata = { title: "Sign in" };

const POINTS = [
  ["The database decides", "Before anything is searched, Postgres filters to the documents your groups can read."],
  ["Answers cite their sources", "The model only sees passages you are cleared for, and every answer lists them."],
  ["Everything is on the record", "Sign-ins and questions go to an append-only, hash-chained audit ledger."],
];

export default function LoginPage() {
  return (
    <div className="min-h-dvh bg-side">
      <header className="mx-auto flex h-14 max-w-[1200px] items-center gap-2 px-6 lg:px-10">
        <span className="grid size-6 place-items-center rounded-[5px] bg-ink font-mono text-[10px] text-canvas">
          EB
        </span>
        <span className="text-[14px] font-medium">Enterprise AI Brain</span>
      </header>

      <main className="mx-auto max-w-[1200px] px-6 pb-16 lg:px-10">
        <div className="grid gap-10 pt-8 lg:grid-cols-[420px_minmax(0,1fr)] lg:gap-14 lg:pt-14">
          <section className="self-start lg:sticky lg:top-8">
            <h1 className="text-[30px] leading-[1.15] font-semibold tracking-[-0.025em]">
              Search your company&apos;s knowledge, only as far as you&apos;re cleared.
            </h1>
            <ul className="mt-6 space-y-3">
              {POINTS.map(([title, body]) => (
                <li key={title} className="text-[14px] leading-6">
                  <span className="font-medium">{title}.</span>{" "}
                  <span className="text-muted">{body}</span>
                </li>
              ))}
            </ul>

            <div className="mt-8 rounded-xl border border-hairline bg-canvas p-6">
              <h2 className="text-[16px] font-semibold">Sign in</h2>
              <p className="mt-1 mb-5 text-[13px] text-muted">Use your work email and password.</p>
              <EmailSignIn />
            </div>
          </section>

          <Suspense fallback={<PickerSkeleton />}>
            <DemoAccounts />
          </Suspense>
        </div>
      </main>
    </div>
  );
}

async function DemoAccounts() {
  if (await getMe()) redirect("/");
  const tenants = await loadPersonas();
  if (!tenants) return <div />;

  return (
    <section>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-[16px] font-semibold">Or sign in as a demo user</h2>
          <p className="mt-1 max-w-[64ch] text-[13px] leading-5 text-muted">
            Two fictional companies, 14 people, 100 documents. The bar under each person has one
            cell per company document; blue means they can read it. Try Aisha (HR) and Leo
            (Engineering) at Kestrel.
          </p>
        </div>
        <span className="rounded border border-hairline bg-canvas px-2 py-1 font-mono text-[11px] text-muted">
          demo mode only
        </span>
      </div>
      <PersonaPicker tenants={tenants} />
    </section>
  );
}

function PickerSkeleton() {
  return (
    <section className="grid gap-5" aria-hidden>
      {[0, 1].map((i) => (
        <div key={i} className="h-[560px] rounded-xl border border-hairline bg-canvas" />
      ))}
    </section>
  );
}
