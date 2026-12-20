import { Suspense } from "react";

import { Sidebar } from "./sidebar";
import { TopBar, TopBarPlaceholder } from "./top-bar";

// The sidebar, top bar and every page read the session, so each streams in behind its own
// boundary (pages wrap their data in <Suspense> with a skeleton from components/ui).
export default function WorkspaceLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="flex min-h-dvh">
      <Suspense fallback={<div className="w-[264px] shrink-0 border-r border-hairline bg-side" />}>
        <Sidebar />
      </Suspense>
      <div className="flex min-w-0 flex-1 flex-col">
        <Suspense fallback={<TopBarPlaceholder />}>
          <TopBar />
        </Suspense>
        <main className="min-w-0 flex-1 px-6 pt-8 pb-20 lg:px-10">{children}</main>
      </div>
    </div>
  );
}
