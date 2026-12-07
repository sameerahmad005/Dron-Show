/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
import type { Metadata, Viewport } from "next";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { ABOUT } from "@/lib/about";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Drone Show — turn a photo into a drone light show", template: "%s · Drone Show" },
  description: "Upload a portrait and render a cinematic drone light show video with formations, fireworks and an original soundtrack.",
  applicationName: ABOUT.app,
  authors: [{ name: ABOUT.developer, url: ABOUT.github }],
  creator: ABOUT.owner,
  publisher: ABOUT.owner,
  other: { copyright: ABOUT.copyright },
};

export const viewport: Viewport = { themeColor: "#03050c", colorScheme: "dark" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col font-sans">
        <SiteHeader />
        <main className="flex flex-1 flex-col">{children}</main>
        <SiteFooter />
      </body>
    </html>
  );
}
