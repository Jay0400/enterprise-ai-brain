import { Suspense } from "react";

import { requireMe } from "@/lib/api";

import { TopBar, TopBarPlaceholder } from "./top-bar";

export default function WorkspaceLayout({ children }: LayoutProps<"/">) {
  return (
    // Everything here depends on the session, so it streams in behind one boundary; the
    // placeholder bar keeps the layout from jumping while it loads.
    <Suspense fallback={<TopBarPlaceholder />}>
      <Workspace>{children}</Workspace>
    </Suspense>
  );
}

async function Workspace({ children }: { children: React.ReactNode }) {
  const me = await requireMe();
  return (
    <>
      <TopBar me={me} />
      <main className="mx-auto w-full max-w-[1120px] px-6 pt-8 pb-16">{children}</main>
    </>
  );
}
