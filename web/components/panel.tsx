// Small layout primitives shared by workspace pages: flat white panels on 1px hairlines.

export function PageHeader({ title, description }: { title: string; description: string }) {
  return (
    <div className="mb-6">
      <h1 className="text-[22px] font-medium tracking-[-0.015em]">{title}</h1>
      <p className="mt-1 max-w-[62ch] text-[14px] leading-6 text-muted">{description}</p>
    </div>
  );
}

export function Panel({
  title,
  meta,
  children,
}: {
  title: string;
  meta?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="border border-hairline bg-panel">
      <div className="flex h-10 items-center justify-between border-b border-hairline px-4">
        <h2 className="text-[13px] font-medium">{title}</h2>
        {meta && <div className="font-mono text-[11px] text-muted">{meta}</div>}
      </div>
      <div className="p-4">{children}</div>
    </section>
  );
}

/** An honest "not built yet" state: says what will be here and which task builds it. */
export function NotYetBuilt({ what, task }: { what: string; task: string }) {
  return (
    <div className="flex min-h-[180px] flex-col justify-center border border-dashed border-hairline px-5 py-6">
      <p className="text-[14px]">{what}</p>
      <p className="mt-1 font-mono text-[11px] text-muted">planned in {task}</p>
    </div>
  );
}
