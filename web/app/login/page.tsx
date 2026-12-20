import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { getMe } from "@/lib/api";
import { loadPersonas } from "@/lib/demo-accounts";

import { EmailSignIn } from "./email-sign-in";
import { PersonaPicker } from "./persona-picker";

export const metadata: Metadata = { title: "Choose who to be" };

const STEPS = [
  {
    n: "01",
    title: "Pick a person",
    body: "Each one belongs to a company and to groups such as HR, Finance or a confidential project.",
  },
  {
    n: "02",
    title: "The database decides",
    body: "Before anything is searched, Postgres filters to the documents that person's groups can read.",
  },
  {
    n: "03",
    title: "Answers cite only that",
    body: "Search and the local AI model never see anything else. Every question lands in an append-only audit log.",
  },
];

export default function LoginPage() {
  return (
    <div className="min-h-dvh">
      <header className="border-b border-hairline bg-panel">
        <div className="mx-auto flex h-14 max-w-[1240px] items-center justify-between px-6 lg:px-10">
          <span className="text-[14px] font-medium tracking-[-0.005em]">Enterprise AI Brain</span>
          <span className="hidden font-mono text-[11px] text-muted sm:block">
            local demo · 2 companies · 100 documents · 14 people
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-[1240px] px-6 lg:px-10">
        <section className="grid gap-10 border-b border-hairline py-14 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:gap-16 lg:py-20">
          <div>
            <p className="font-mono text-[12px] tracking-wide text-muted">
              PERMISSION-AWARE COMPANY KNOWLEDGE
            </p>
            <h1 className="mt-5 max-w-[18ch] text-[40px] leading-[1.08] font-medium tracking-[-0.03em] sm:text-[52px]">
              Ask your company&apos;s documents. Get answers only from what you&apos;re cleared to read.
            </h1>
            <p className="mt-6 max-w-[54ch] text-[17px] leading-7 text-muted">
              Two fictional companies, 100 internal documents, 14 people with different roles and
              groups. Sign in as any of them and the same system shows a different slice of the
              company, enforced in the database, not in the interface.
            </p>
          </div>
          <ol className="self-end border-t border-ink">
            {STEPS.map((step) => (
              <li
                key={step.n}
                className="grid grid-cols-[44px_minmax(0,1fr)] gap-x-3 border-b border-hairline py-5"
              >
                <span className="font-mono text-[12px] text-muted">{step.n}</span>
                <span>
                  <span className="block text-[15px] font-medium">{step.title}</span>
                  <span className="mt-1 block text-[14px] leading-6 text-muted">{step.body}</span>
                </span>
              </li>
            ))}
          </ol>
        </section>

        <Suspense fallback={<PickerSkeleton />}>
          <Entry />
        </Suspense>
      </main>
    </div>
  );
}

async function Entry() {
  if (await getMe()) redirect("/");
  const tenants = await loadPersonas();

  return (
    <>
      {tenants && (
        <section className="py-12">
          <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
            <div>
              <h2 className="text-[26px] font-medium tracking-[-0.02em]">Choose who to be</h2>
              <p className="mt-1 max-w-[70ch] text-[14px] leading-6 text-muted">
                The bar under each person has one cell per company document; green means they can
                read it. Try Aisha (HR) and Leo (Engineering) at Kestrel, then anyone at
                Brightwater.
              </p>
            </div>
            <span className="border border-hairline bg-panel px-2 py-1 font-mono text-[11px] text-muted">
              demo accounts · one click
            </span>
          </div>
          <PersonaPicker tenants={tenants} />
        </section>
      )}

      <section className={`pb-16 ${tenants ? "border-t border-hairline pt-10" : "pt-12"}`}>
        <h2 className="text-[15px] font-medium">Sign in with email</h2>
        <p className="mt-1 mb-4 text-[13px] text-muted">
          Use your account email and password.
        </p>
        <div className="max-w-[760px]">
          <EmailSignIn />
        </div>
      </section>
    </>
  );
}

function PickerSkeleton() {
  return (
    <section className="grid gap-6 py-12 lg:grid-cols-2" aria-hidden>
      {[0, 1].map((i) => (
        <div key={i} className="h-[560px] border border-hairline bg-panel" />
      ))}
    </section>
  );
}
