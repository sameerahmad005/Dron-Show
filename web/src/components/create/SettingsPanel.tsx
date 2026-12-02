/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
"use client";

import { COLOR_PROFILES, DURATIONS, naturalDuration, Quality, RESOLUTIONS, ShowSettings, THEMES } from "@/lib/settings";
import { Card, Segmented, Slider, Toggle } from "../ui";

type Set = <K extends keyof ShowSettings>(k: K, v: ShowSettings[K]) => void;

const QUALITIES: { value: Quality; label: string; hint: string }[] = [
  { value: "low", label: "Low", hint: "Fastest render" },
  { value: "medium", label: "Medium", hint: "Balanced" },
  { value: "high", label: "High", hint: "Recommended" },
  { value: "ultra", label: "Ultra", hint: "Slowest, finest glow" },
];

export function SettingsPanel({ s, set }: { s: ShowSettings; set: Set }) {
  const natural = naturalDuration(s.formations.length);
  return (
    <div className="space-y-6">
      <Card title="2 · Animation settings" subtitle="These values are sent to the render engine exactly as shown.">
        <div className="grid gap-6 sm:grid-cols-2">
          <Slider label="Drones" value={s.drones} min={200} max={12000} step={100} onChange={(v) => set("drones", v)}
            format={(v) => v.toLocaleString()} hint="The live preview shows up to 4,000; the MP4 uses the full count." />
          <Slider label="Portrait detail" value={s.detail} min={0} max={1} step={0.05} onChange={(v) => set("detail", v)}
            format={(v) => v.toFixed(2)} hint="More drones on facial edges (eyes, mouth, outline)." />
          <Segmented label="Duration" value={s.duration} onChange={(v) => set("duration", v)}
            options={DURATIONS.map((d) => ({ ...d, label: d.value === null ? `Auto (${natural} s)` : d.label }))} />
          <Segmented label="Frame rate" value={s.fps} onChange={(v) => set("fps", v)}
            options={[{ value: 24, label: "24 fps" }, { value: 30, label: "30 fps" }, { value: 60, label: "60 fps" }] as const} />
          <Segmented label="Resolution" value={s.resolution} onChange={(v) => set("resolution", v)}
            options={RESOLUTIONS.map((r) => ({ value: r.value as string, label: r.label, hint: r.hint }))} />
          <Segmented label="Quality" value={s.quality} onChange={(v) => set("quality", v)} options={QUALITIES} />
        </div>
      </Card>

      <Card title="Portrait look" subtitle="How the photo is turned into drones.">
        <div className="grid gap-6 sm:grid-cols-2">
          <fieldset className="sm:col-span-2">
            <legend className="text-sm font-medium">Colour profile</legend>
            <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {COLOR_PROFILES.map((c) => (
                <button key={c.value} type="button" aria-pressed={s.color === c.value} onClick={() => set("color", c.value)}
                  className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-left text-sm transition ${s.color === c.value ? "border-electric bg-electric/10" : "border-line hover:border-electric/50"}`}>
                  <span className="h-4 w-4 shrink-0 rounded-full ring-1 ring-white/20" style={{ background: c.swatch }} />
                  {c.label}
                </button>
              ))}
            </div>
          </fieldset>
          <Segmented label="Background removal" value={s.bg} onChange={(v) => set("bg", v)} options={[
            { value: "auto", label: "Automatic", hint: "Fast edge-based subject detection" },
            { value: "ai", label: "AI (if installed)", hint: "Uses rembg on the server; falls back to Automatic" },
            { value: "keep", label: "Keep background" },
          ] as const} />
          <fieldset>
            <legend className="text-sm font-medium">Theme colour</legend>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              {THEMES.map((t) => (
                <button key={t.value} type="button" title={t.label} aria-label={`Theme ${t.label}`} aria-pressed={s.theme === t.value}
                  onClick={() => set("theme", t.value)} style={{ background: t.value }}
                  className={`h-8 w-8 rounded-full transition ${s.theme === t.value ? "ring-2 ring-white ring-offset-2 ring-offset-ink-900" : "opacity-70 hover:opacity-100"}`} />
              ))}
              <input type="color" aria-label="Custom theme colour" value={s.theme} onChange={(e) => set("theme", e.target.value)}
                className="h-8 w-10 cursor-pointer rounded border border-line bg-transparent" />
            </div>
          </fieldset>
          <Slider label="Brightness" value={s.brightness} min={0.3} max={2} step={0.05} onChange={(v) => set("brightness", v)} format={(v) => v.toFixed(2)} />
          <Slider label="Contrast" value={s.contrast} min={0.5} max={2} step={0.05} onChange={(v) => set("contrast", v)} format={(v) => v.toFixed(2)} />
          <Slider label="Dark cut-off" value={s.dark_cut} min={0} max={60} onChange={(v) => set("dark_cut", v)}
            format={(v) => `${v}%`} hint="The darkest part of the photo is left without drones (cleaner silhouettes)." />
          <div className="space-y-4">
            <Toggle label="Invert tones" checked={s.invert} onChange={(v) => set("invert", v)} hint="For dark subjects on light backgrounds." />
            <Toggle label="Fireworks" checked={s.fireworks} onChange={(v) => set("fireworks", v)} hint="Shells burst around the reveal." />
          </div>
          <div className="sm:col-span-2">
            <label htmlFor="caption" className="text-sm font-medium">Finale caption (optional)</label>
            <input id="caption" maxLength={40} value={s.text} onChange={(e) => set("text", e.target.value)} placeholder="e.g. HAPPY BIRTHDAY"
              className="mt-2 w-full rounded-lg border border-line bg-ink-900/70 px-3 py-2 text-sm outline-none focus:border-electric" />
            <p className="mt-1 text-xs text-mist">Shown under the portrait in the finale and used by the Text formation.</p>
          </div>
        </div>
      </Card>
    </div>
  );
}
