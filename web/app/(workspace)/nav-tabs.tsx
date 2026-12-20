"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export type Tab = { href: string; label: string };

export function NavTabs({ tabs }: { tabs: Tab[] }) {
  const pathname = usePathname();

  return (
    <nav aria-label="Workspace" className="flex h-full items-stretch gap-1">
      {tabs.map((tab) => {
        const active = tab.href === "/" ? pathname === "/" : pathname.startsWith(tab.href);
        return (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={active ? "page" : undefined}
            className={[
              "relative flex items-center px-2.5 text-[13px] transition-colors",
              active ? "text-ink" : "text-muted hover:text-ink",
              // The active tab sits on the bar's bottom hairline with a 1px ink rule.
              active ? "after:absolute after:inset-x-2.5 after:-bottom-px after:h-px after:bg-ink" : "",
            ].join(" ")}
          >
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
