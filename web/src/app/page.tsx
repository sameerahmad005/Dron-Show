/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
import Link from "next/link";
import { HeroShow } from "@/components/HeroShow";

const FEATURES = [
  ["Portrait accurate", "Subject detection, background removal and edge-weighted sampling keep eyes, mouth and outline readable."],
  ["Cinematic choreography", "Launch, vortex, rotating sphere, galaxy, DNA helix, heart, star, wave, logo, text and custom shapes."],
  ["Fireworks", "Nine shell styles: peony, chrysanthemum, ring, willow, palm, comet, strobe, heart and crackle."],
  ["Original soundtrack", "Synthesized score and effects, timed to every launch, impact and burst. Bring your own music too."],
  ["Film-grade look", "Depth, bloom, light trails, anti-aliased drones, haze, stars and a parallax skyline."],
  ["Ready to share", "Vertical, landscape or square MP4 with audio, up to 60 fps."],
];

const STEPS = ["Upload photo", "Tune settings", "Pick formations", "Choose sound", "Preview", "Render MP4"];

export default function Home() {
  return (
    <div className="mx-auto w-full max-w-7xl px-4 sm:px-6">
      <section className="grid items-center gap-12 py-16 lg:grid-cols-[1.1fr_0.9fr] lg:py-24">
        <div className="animate-fade-up">
          <p className="inline-flex rounded-full border border-gold/30 bg-gold/10 px-3 py-1 text-xs font-medium text-gold-soft">
            Photo → drone light show
          </p>
          <h1 className="mt-5 font-display text-4xl font-bold leading-[1.05] tracking-tight sm:text-6xl">
            Your portrait, <span className="text-gradient">written in thousands of lights</span>
          </h1>
          <p className="mt-6 max-w-xl text-lg text-mist">
            Upload a photo and watch a swarm launch, spin into a vortex, form a glowing sphere and reveal your face over the city,
            with fireworks and a soundtrack composed for every beat.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="/create" className="rounded-xl bg-gradient-to-r from-electric to-violet px-6 py-3 font-semibold text-white shadow-glow hover:brightness-110">
              Create your show
            </Link>
            <Link href="/about" className="rounded-xl border border-line px-6 py-3 font-semibold hover:border-electric/60">How it works</Link>
          </div>
        </div>
        <div className="mx-auto w-full max-w-[340px] animate-float">
          <div className="overflow-hidden rounded-[2rem] border border-line bg-black shadow-glow" style={{ aspectRatio: "9 / 16" }}>
            <HeroShow />
          </div>
        </div>
      </section>

      <section aria-labelledby="features" className="py-12">
        <h2 id="features" className="font-display text-2xl font-semibold">Everything a real show has</h2>
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(([t, d]) => (
            <div key={t} className="glass rounded-2xl p-5">
              <h3 className="font-semibold text-electric-soft">{t}</h3>
              <p className="mt-2 text-sm text-mist">{d}</p>
            </div>
          ))}
        </div>
      </section>

      <section aria-labelledby="how" className="py-12">
        <h2 id="how" className="font-display text-2xl font-semibold">Six steps to your video</h2>
        <ol className="mt-6 grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {STEPS.map((s, i) => (
            <li key={s} className="glass rounded-xl p-4">
              <span className="font-mono text-xs text-gold">0{i + 1}</span>
              <p className="mt-1 font-medium">{s}</p>
            </li>
          ))}
        </ol>
        <div className="mt-10 text-center">
          <Link href="/create" className="inline-flex rounded-xl bg-gradient-to-r from-gold to-electric px-6 py-3 font-semibold text-ink-950 shadow-glow">
            Start now: previewing is free
          </Link>
        </div>
      </section>
    </div>
  );
}
