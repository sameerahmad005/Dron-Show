/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
import Link from "next/link";
import { ABOUT } from "@/lib/about";

export function SiteFooter() {
  return (
    <footer className="relative z-10 mt-auto border-t border-line bg-ink-950/60 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-col gap-2 px-4 py-8 text-sm text-mist sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <p>{ABOUT.copyright} Developed by {ABOUT.developer}.</p>
        <div className="flex gap-4">
          <a href={ABOUT.github} className="hover:text-snow" rel="noopener noreferrer" target="_blank">GitHub</a>
          <a href={ABOUT.website} className="hover:text-snow" rel="noopener noreferrer" target="_blank">Website</a>
          <Link href="/about" className="hover:text-snow">About &amp; copyright</Link>
        </div>
      </div>
    </footer>
  );
}
