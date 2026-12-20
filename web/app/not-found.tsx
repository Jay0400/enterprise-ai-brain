import Link from "next/link";

export default function NotFound() {
  return (
    <main className="flex min-h-[60dvh] flex-col items-center justify-center px-4 text-center">
      <p className="font-mono text-[12px] text-muted">404</p>
      <h1 className="mt-2 text-[19px] font-medium">Page not found</h1>
      <p className="mt-1 text-[13px] text-muted">
        It does not exist, or your role does not have access to it.
      </p>
      <Link
        href="/"
        className="mt-5 inline-flex h-8 items-center rounded-sm border border-hairline bg-panel px-3 text-[13px] hover:border-ink"
      >
        Back to the workspace
      </Link>
    </main>
  );
}
