"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export type NavItem = { href: string; label: string; hint: string; tag?: string };

export function NavLinks({ items }: { items: NavItem[] }) {
  const pathname = usePathname();

  return (
    <nav aria-label="Workspace" className="px-3 py-4">
      <ul className="space-y-0.5">
        {items.map((item) => {
          const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={[
                  "relative block px-3 py-2.5 transition-colors",
                  active ? "bg-rail-hover" : "hover:bg-rail-hover",
                  // The active item is marked with a solid 2px bar on the left edge.
                  active ? "before:absolute before:inset-y-2 before:left-0 before:w-0.5 before:bg-rail-text" : "",
                ].join(" ")}
              >
                <span className="flex items-center justify-between gap-2">
                  <span className={`text-[14px] ${active ? "text-rail-text" : "text-rail-text/85"}`}>
                    {item.label}
                  </span>
                  {item.tag && (
                    <span className="border border-rail-line px-1 font-mono text-[10px] text-rail-muted">
                      {item.tag}
                    </span>
                  )}
                </span>
                <span className="block text-[12px] text-rail-muted">{item.hint}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
