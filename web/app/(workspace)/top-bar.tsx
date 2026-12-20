import Link from "next/link";

import type { Me, Role } from "@/lib/types";

import { NavTabs, type Tab } from "./nav-tabs";
import { SignOutButton } from "./sign-out-button";

// Which roles see which tab. The API enforces the same rules; hiding a tab is only courtesy.
const TABS: (Tab & { roles: readonly Role[] })[] = [
  { href: "/", label: "Query", roles: ["employee", "admin", "auditor"] },
  { href: "/documents", label: "Documents", roles: ["admin"] },
  { href: "/audit", label: "Audit Log", roles: ["auditor"] },
];

export function tabsFor(role: Role): Tab[] {
  return TABS.filter((tab) => tab.roles.includes(role)).map(({ href, label }) => ({
    href,
    label,
  }));
}

function Bar({ children }: { children: React.ReactNode }) {
  return (
    <header className="sticky top-0 z-10 h-12 border-b border-hairline bg-panel">
      <div className="mx-auto flex h-full w-full max-w-[1120px] items-center gap-5 px-6">
        {children}
      </div>
    </header>
  );
}

function Wordmark() {
  return (
    <Link href="/" className="shrink-0 text-[13px] font-medium tracking-[-0.005em]">
      Enterprise AI Brain
    </Link>
  );
}

export function TopBar({ me }: { me: Me }) {
  return (
    <Bar>
      <Wordmark />
      <span
        title={me.tenant.name}
        className="inline-flex h-6 shrink-0 items-center gap-1.5 rounded-sm border border-hairline px-2 text-[12px]"
      >
        <span className="text-muted">tenant</span>
        <span className="font-mono">{me.tenant.slug}</span>
      </span>

      <NavTabs tabs={tabsFor(me.role)} />

      <div className="ml-auto flex shrink-0 items-center gap-3">
        <span className="hidden text-right leading-tight sm:block">
          <span className="block text-[12px]">{me.name}</span>
          <span className="block font-mono text-[11px] text-muted">{me.role}</span>
        </span>
        <SignOutButton csrfToken={me.csrf_token} />
      </div>
    </Bar>
  );
}

/** Same height and frame as the real bar, shown while the session loads. */
export function TopBarPlaceholder() {
  return (
    <Bar>
      <Wordmark />
    </Bar>
  );
}
