import type { Metadata } from "next";
// Geist is bundled by the `geist` npm package and served from this app (next/font/local under
// the hood). No request ever goes to Google Fonts.
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Enterprise AI Brain", template: "%s · Enterprise AI Brain" },
  description: "Permission-aware answers from your organization's documents.",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${GeistSans.variable} ${GeistMono.variable}`}>
      <body className="min-h-dvh">{children}</body>
    </html>
  );
}
