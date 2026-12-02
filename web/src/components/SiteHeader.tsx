/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
import Link from "next/link";
import { Logo } from "./Logo";

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-ink-950/70 backdrop-blur-xl">
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-6 px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2.5 font-display font-semibold tracking-tight">
          <Logo className="h-7 w-7 text-electric" />
          Drone Show
        </Link>
        <nav className="ml-auto flex items-center gap-1 text-sm">
          <Link href="/create" className="rounded-lg px-3 py-2 text-mist hover:text-snow">Create</Link>
          <Link href="/about" className="rounded-lg px-3 py-2 text-mist hover:text-snow">About</Link>
          <Link href="/create" className="ml-2 rounded-lg bg-gradient-to-r from-electric to-violet px-4 py-2 font-semibold text-white shadow-glow">
            Start a show
          </Link>
        </nav>
      </div>
    </header>
  );
}
