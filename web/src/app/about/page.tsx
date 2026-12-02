/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
import type { Metadata } from "next";
import { Logo } from "@/components/Logo";
import { ABOUT } from "@/lib/about";

export const metadata: Metadata = { title: "About & copyright" };

export default function AboutPage() {
  return (
    <div className="mx-auto w-full max-w-3xl space-y-8 px-4 py-16 sm:px-6">
      <div className="flex items-center gap-4">
        <Logo className="h-12 w-12 text-electric" />
        <div>
          <h1 className="font-display text-3xl font-bold">{ABOUT.app}</h1>
          <p className="text-sm text-mist">Version {ABOUT.version}</p>
        </div>
      </div>

      <section className="glass rounded-2xl p-6">
        <h2 className="font-display text-lg font-semibold">About</h2>
        <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-[140px_1fr]">
          <dt className="text-mist">Owner</dt><dd>{ABOUT.owner}</dd>
          <dt className="text-mist">Developer</dt><dd>{ABOUT.developer}</dd>
          <dt className="text-mist">GitHub</dt>
          <dd><a className="text-electric-soft hover:underline" href={ABOUT.github} rel="noopener noreferrer" target="_blank">{ABOUT.github}</a></dd>
          <dt className="text-mist">Website</dt>
          <dd><a className="text-electric-soft hover:underline" href={ABOUT.website} rel="noopener noreferrer" target="_blank">{ABOUT.website}</a></dd>
        </dl>
      </section>

      <section className="glass rounded-2xl p-6 text-sm leading-relaxed text-mist">
        <h2 className="font-display text-lg font-semibold text-snow">How it works</h2>
        <p className="mt-3">
          This site lets you design a show and plays a real-time preview in your browser. When you render, your photo and settings are
          sent to the Drone Show render service, where the Python engine draws every frame (depth, bloom, trails, fireworks), synthesizes
          the soundtrack on the same timeline, and encodes an MP4 with FFmpeg. Uploaded files and rendered videos are deleted
          automatically after the service&apos;s retention period.
        </p>
      </section>

      <section className="glass rounded-2xl p-6 text-sm leading-relaxed text-mist">
        <h2 className="font-display text-lg font-semibold text-snow">Copyright</h2>
        <p className="mt-3">{ABOUT.copyright}</p>
        <p className="mt-2">
          Drone Show, its source code, the emblem and the built-in synthesized music and sound effects are proprietary works of {ABOUT.owner}.
          Use, copying, modification or distribution requires written permission. Third-party open-source components remain under their
          own licences (see the NOTICE file).
        </p>
        <p className="mt-2">
          Copyright notices and metadata identify the author. They are a legal notice, not a technical lock. Videos you render carry
          attribution in their metadata.
        </p>
        <p className="mt-2">You keep the rights to the photos and music you upload. Only upload content you are allowed to use.</p>
      </section>
    </div>
  );
}
