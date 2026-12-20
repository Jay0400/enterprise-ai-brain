import { Suspense } from "react";

import { requireMe } from "@/lib/api";

import { SideRail, SideRailPlaceholder } from "./side-rail";

// The rail and every page read the session, so each streams in behind its own boundary
// (pages wrap their data in <Suspense> with a skeleton from components/ui).
export default function WorkspaceLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="lg:grid lg:min-h-dvh lg:grid-cols-[248px_minmax(0,1fr)]">
      <Suspense fallback={<SideRailPlaceholder />}>
        <Rail />
      </Suspense>
      <main className="min-w-0 px-6 pt-10 pb-20 lg:px-12">
        <div className="mx-auto max-w-[1120px]">{children}</div>
      </main>
    </div>
  );
}

async function Rail() {
  const me = await requireMe();
  return <SideRail me={me} />;
}
