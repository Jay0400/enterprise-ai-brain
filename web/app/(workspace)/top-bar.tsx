import { requireMe } from "@/lib/api";
import { demoModeEnabled, loadPersonas } from "@/lib/demo-accounts";

import { SignOutButton } from "./sign-out-button";
import { SwitchUser } from "./switch-user";

export async function TopBar() {
  const me = await requireMe();
  const personas = demoModeEnabled() ? await loadPersonas() : null;
  return (
    <header className="sticky top-0 z-10 flex h-14 items-center gap-3 border-b border-hairline bg-canvas/95 px-6 backdrop-blur-sm lg:px-8">
      <div className="flex min-w-0 items-center gap-2 text-[13px]">
        <span className="truncate font-medium">{me.tenant.name}</span>
        <span className="rounded border border-hairline px-1.5 py-px font-mono text-[11px] text-muted">
          {me.tenant.slug}
        </span>
      </div>
      <div className="ml-auto flex items-center gap-2">
        {personas && <SwitchUser tenants={personas} current={me.email} />}
        <div className="hidden items-center gap-2 border-l border-hairline pl-3 sm:flex">
          <span className="grid size-7 place-items-center rounded-full bg-wash text-[11px] font-medium">
            {initials(me.name)}
          </span>
          <span className="leading-tight">
            <span className="block text-[13px]">{me.name}</span>
            <span className="block font-mono text-[11px] text-faint">
              {me.role}
              {me.groups.length > 0 && ` · ${me.groups.map((g) => g.slug).join(", ")}`}
            </span>
          </span>
        </div>
        <SignOutButton csrfToken={me.csrf_token} />
      </div>
    </header>
  );
}

export function TopBarPlaceholder() {
  return <div className="h-14 border-b border-hairline" />;
}

function initials(name: string): string {
  return name
    .split(/\s+/)
    .map((part) => part[0] ?? "")
    .join("")
    .slice(0, 2)
    .toUpperCase();
}
