import Link from "next/link";

import type { Me, Role } from "@/lib/types";

import { NavLinks, type NavItem } from "./nav-links";
import { SignOutButton } from "./sign-out-button";

// Which roles see which section. The API enforces the same rules; hiding a link is courtesy.
const ALL: readonly Role[] = ["employee", "admin", "auditor"];
const NAV: { item: NavItem; roles: readonly Role[] }[] = [
  { item: { href: "/", label: "Library", hint: "documents you can read" }, roles: ALL },
  { item: { href: "/ask", label: "Ask", hint: "cited answers", tag: "next" }, roles: ALL },
  {
    item: { href: "/documents", label: "Access control", hint: "every document, who can read it" },
    roles: ["admin"],
  },
  { item: { href: "/audit", label: "Audit log", hint: "who did what, when" }, roles: ["auditor"] },
];

function navFor(role: Role): NavItem[] {
  return NAV.filter((entry) => entry.roles.includes(role)).map((entry) => entry.item);
}

function Frame({ children }: { children: React.ReactNode }) {
  return (
    <aside className="flex flex-col bg-rail text-rail-text lg:sticky lg:top-0 lg:h-dvh">
      <div className="flex h-14 shrink-0 items-center border-b border-rail-line px-5">
        <Link href="/" className="text-[14px] font-medium tracking-[-0.005em]">
          Enterprise AI Brain
        </Link>
      </div>
      {children}
    </aside>
  );
}

export function SideRail({ me }: { me: Me }) {
  return (
    <Frame>
      <div className="border-b border-rail-line px-5 py-4">
        <p className="font-mono text-[10px] tracking-wide text-rail-muted">COMPANY</p>
        <p className="mt-1 text-[14px] leading-5">{me.tenant.name}</p>
        <p className="font-mono text-[11px] text-rail-muted">{me.tenant.slug}</p>
      </div>

      <NavLinks items={navFor(me.role)} />

      <div className="mt-auto border-t border-rail-line px-5 py-4">
        <p className="text-[14px] leading-5">{me.name}</p>
        <p className="truncate font-mono text-[11px] text-rail-muted">{me.email}</p>
        <div className="mt-3 flex flex-wrap gap-1.5">
          <span className="border border-rail-text/70 px-1.5 py-px font-mono text-[11px]">
            {me.role}
          </span>
          {me.groups.map((g) => (
            <span
              key={g.slug}
              className="border border-rail-line px-1.5 py-px font-mono text-[11px] text-rail-muted"
            >
              {g.slug}
            </span>
          ))}
          {me.groups.length === 0 && (
            <span className="font-mono text-[11px] text-rail-muted">no groups</span>
          )}
        </div>
        <SignOutButton csrfToken={me.csrf_token} />
      </div>
    </Frame>
  );
}

export function SideRailPlaceholder() {
  return (
    <Frame>
      <div className="flex-1" />
    </Frame>
  );
}
