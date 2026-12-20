"use client";

export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  // Server errors arrive with a generic message and a digest that matches the server logs.
  const digest = error instanceof Error && "digest" in error ? String(error.digest) : null;

  return (
    <main className="flex min-h-[60dvh] flex-col items-center justify-center px-4 text-center">
      <h1 className="text-[19px] font-medium">Something went wrong</h1>
      <p className="mt-1 max-w-[46ch] text-[13px] leading-5 text-muted">
        The workspace could not load. If this keeps happening, check that the API and database
        are running.
      </p>
      {digest && <p className="mt-2 font-mono text-[11px] text-muted">ref {digest}</p>}
      <button
        type="button"
        onClick={() => retry()}
        className="mt-5 h-8 rounded-sm border border-hairline bg-panel px-3 text-[13px] hover:border-ink"
      >
        Try again
      </button>
    </main>
  );
}
