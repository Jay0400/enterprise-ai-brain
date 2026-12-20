"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, useSyncExternalStore } from "react";

import {
  LedgerIcon,
  PanelIcon,
  PeopleIcon,
  PlusIcon,
  SearchIcon,
  ShieldIcon,
  VaultIcon,
} from "@/components/icons";
import { readRecentSearches, subscribeRecentSearches } from "@/lib/recent-searches";

import { SIDEBAR_COOKIE, type NavIcon, type NavItem, type StatusItem } from "./sidebar-config";

const ICONS: Record<NavIcon, typeof SearchIcon> = {
  search: SearchIcon,
  vault: VaultIcon,
  people: PeopleIcon,
  shield: ShieldIcon,
  ledger: LedgerIcon,
};

const DOT: Record<StatusItem["state"], string> = {
  ok: "bg-accent",
  down: "bg-alert",
  off: "border border-faint bg-transparent",
};

export function SidebarShell({
  initiallyCollapsed,
  items,
  statuses,
}: {
  initiallyCollapsed: boolean;
  items: NavItem[];
  statuses: StatusItem[];
}) {
  const [collapsed, setCollapsed] = useState(initiallyCollapsed);
  const pathname = usePathname();

  function toggle() {
    const next = !collapsed;
    setCollapsed(next);
    // Remembered for the next server render, so the sidebar never flashes open.
    document.cookie = `${SIDEBAR_COOKIE}=${next ? "collapsed" : "open"}; path=/; max-age=31536000; samesite=lax`;
  }

  return (
    <aside
      className={[
        "sticky top-0 flex h-dvh shrink-0 flex-col border-r border-hairline bg-side transition-[width] duration-150",
        collapsed ? "w-[60px]" : "w-[264px]",
      ].join(" ")}
    >
      <div className="flex h-14 items-center justify-between gap-2 px-3">
        {!collapsed && (
          <Link href="/" className="flex items-center gap-2 px-1 text-[14px] font-medium">
            <span className="grid size-6 place-items-center rounded-[5px] bg-ink font-mono text-[10px] text-canvas">
              EB
            </span>
            Enterprise AI Brain
          </Link>
        )}
        <button
          type="button"
          onClick={toggle}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!collapsed}
          className="grid size-8 place-items-center rounded-md text-muted hover:bg-wash hover:text-ink"
        >
          <PanelIcon />
        </button>
      </div>

      <div className="px-3 pb-2">
        <Link
          href="/"
          className={[
            "flex h-9 items-center gap-2 rounded-md border border-hairline bg-canvas text-[13px] font-medium hover:border-faint",
            collapsed ? "justify-center" : "px-3",
          ].join(" ")}
          aria-label="New search"
        >
          <PlusIcon />
          {!collapsed && "New Search"}
        </Link>
      </div>

      <nav aria-label="Workspace" className="px-3 py-2">
        <ul className="space-y-0.5">
          {items.map((item) => {
            const Icon = ICONS[item.icon];
            const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  title={collapsed ? item.label : undefined}
                  aria-current={active ? "page" : undefined}
                  className={[
                    "flex h-9 items-center gap-2.5 rounded-md text-[13px]",
                    collapsed ? "justify-center" : "px-2.5",
                    active ? "bg-canvas font-medium text-ink ring-1 ring-hairline" : "text-muted hover:bg-wash hover:text-ink",
                  ].join(" ")}
                >
                  <Icon className={active ? "text-accent" : undefined} />
                  {!collapsed && item.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      {!collapsed && <RecentSearches />}

      <div className="mt-auto border-t border-hairline px-3 py-3">
        <ul className={collapsed ? "flex flex-col items-center gap-2 py-1" : "space-y-1.5"}>
          {statuses.map((s) => (
            <li key={s.label} title={`${s.label}: ${s.value}${s.detail ? ` · ${s.detail}` : ""}`} className="px-1">
              <div className="flex items-center gap-2 text-[12px] text-muted">
                <span className={`size-1.5 shrink-0 rounded-full ${DOT[s.state]}`} aria-hidden="true" />
                {!collapsed && (
                  <>
                    <span>{s.label}</span>
                    <span className="ml-auto font-mono text-[11px] text-faint">{s.value}</span>
                  </>
                )}
              </div>
              {!collapsed && s.detail && (
                <code className="mt-0.5 block truncate pl-3.5 font-mono text-[10.5px] text-faint">{s.detail}</code>
              )}
            </li>
          ))}
        </ul>
      </div>
    </aside>
  );
}

function RecentSearches() {
  // Kept in this browser tab only (sessionStorage), like the T09 query page's history.
  const recent = useSyncExternalStore(subscribeRecentSearches, readRecentSearches, () => null);
  return (
    <section className="min-h-0 flex-1 overflow-y-auto px-3 py-3">
      <h2 className="px-2.5 pb-1.5 text-[11px] font-medium tracking-wide text-faint uppercase">
        Recent searches
      </h2>
      {recent && recent.length > 0 ? (
        <ul className="space-y-0.5">
          {recent.map((q) => (
            <li key={q} className="truncate rounded-md px-2.5 py-1.5 text-[13px] text-muted" title={q}>
              {q}
            </li>
          ))}
        </ul>
      ) : (
        <p className="px-2.5 text-[12px] leading-5 text-faint">No searches in this tab yet.</p>
      )}
    </section>
  );
}
