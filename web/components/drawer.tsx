"use client";

import { useEffect, useRef } from "react";

/** A right-hand panel with a title, a close button and Esc to close (not modal). */
export function Drawer({
  title,
  subtitle,
  onClose,
  children,
  footer,
}: {
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: React.ReactNode;
  footer?: React.ReactNode;
}) {
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <aside
      role="dialog"
      aria-modal="false"
      aria-labelledby="drawer-title"
      className="fixed inset-y-0 right-0 z-30 flex w-full max-w-[480px] flex-col border-l border-hairline bg-canvas text-left"
    >
      <header className="flex items-start gap-3 border-b border-hairline px-5 py-3.5">
        <div className="min-w-0 flex-1">
          <h2 id="drawer-title" className="truncate text-[14px] font-semibold">
            {title}
          </h2>
          {subtitle && <p className="truncate text-[12px] text-muted">{subtitle}</p>}
        </div>
        <button
          ref={closeRef}
          type="button"
          onClick={onClose}
          className="rounded-md px-2 py-1 text-[12px] text-muted hover:bg-wash hover:text-ink"
        >
          Close <span className="text-faint">Esc</span>
        </button>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
      {footer && <footer className="border-t border-hairline px-5 py-3">{footer}</footer>}
    </aside>
  );
}
