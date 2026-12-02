/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
"use client";

import { FormationName, FORMATIONS, PRESETS, ShowSettings } from "@/lib/settings";
import { Card, FilePick, Notice } from "../ui";

export function FormationPicker({ s, setFormations, setTheme, logo, setLogo, custom, setCustom, customError }: {
  s: ShowSettings;
  setFormations: (f: FormationName[]) => void;
  setTheme: (t: string) => void;
  logo: File | null;
  setLogo: (f: File | null) => void;
  custom: File | null;
  setCustom: (f: File | null) => void;
  customError: string | null;
}) {
  const on = (f: FormationName) => s.formations.includes(f);
  const toggle = (f: FormationName) => setFormations(on(f) ? s.formations.filter((x) => x !== f) : [...s.formations, f]);
  const move = (i: number, d: number) => {
    const a = [...s.formations];
    const j = i + d;
    if (j < 0 || j >= a.length) return;
    [a[i], a[j]] = [a[j], a[i]];
    setFormations(a);
  };
  return (
    <div className="space-y-6">
      <Card title="3 · Formations" subtitle="Every show flies ground → vortex → sphere → your extras → portrait reveal → finale. Each extra adds 5 s.">
        <div className="text-sm font-medium">Presets</div>
        <div className="mt-2 grid gap-2 sm:grid-cols-3">
          {PRESETS.map((p) => {
            const active = p.formations.join() === s.formations.join();
            return (
              <button key={p.name} type="button" aria-pressed={active}
                onClick={() => { setFormations(p.formations); setTheme(p.theme); }}
                className={`rounded-xl border p-3 text-left transition ${active ? "border-gold bg-gold/10" : "border-line hover:border-gold/50"}`}>
                <div className="font-medium">{p.name}</div>
                <div className="text-xs text-mist">{p.blurb}</div>
              </button>
            );
          })}
        </div>

        <div className="mt-6 text-sm font-medium">Add formations</div>
        <div className="mt-2 grid gap-2 sm:grid-cols-3">
          {FORMATIONS.map((f) => (
            <button key={f.value} type="button" aria-pressed={on(f.value)} onClick={() => toggle(f.value)}
              className={`rounded-xl border p-3 text-left transition ${on(f.value) ? "border-electric bg-electric/10 shadow-glow" : "border-line hover:border-electric/50"}`}>
              <div className="flex items-center justify-between">
                <span className="font-medium">{f.label}</span>
                <span className={`h-4 w-4 rounded border ${on(f.value) ? "border-electric bg-electric" : "border-line"}`} />
              </div>
              <div className="text-xs text-mist">{f.blurb}</div>
            </button>
          ))}
        </div>

        {s.formations.length > 0 && (
          <div className="mt-6">
            <div className="text-sm font-medium">Running order</div>
            <ol className="mt-2 space-y-1.5">
              {s.formations.map((f, i) => (
                <li key={f} className="flex items-center gap-3 rounded-lg border border-line bg-ink-900/50 px-3 py-2 text-sm">
                  <span className="w-5 font-mono text-xs text-mist">{i + 1}</span>
                  <span className="flex-1">{FORMATIONS.find((x) => x.value === f)?.label}</span>
                  <button type="button" aria-label="Move up" disabled={i === 0} onClick={() => move(i, -1)} className="px-1 text-mist hover:text-snow disabled:opacity-30">↑</button>
                  <button type="button" aria-label="Move down" disabled={i === s.formations.length - 1} onClick={() => move(i, 1)} className="px-1 text-mist hover:text-snow disabled:opacity-30">↓</button>
                  <button type="button" aria-label={`Remove ${f}`} onClick={() => toggle(f)} className="px-1 text-danger">×</button>
                </li>
              ))}
            </ol>
          </div>
        )}
      </Card>

      {(on("logo") || on("custom") || on("text")) && (
        <Card title="Formation assets">
          <div className="space-y-5">
            {on("logo") && (
              <FilePick label="Logo image (optional)" accept=".png,.jpg,.jpeg,.webp,.bmp" file={logo} onFile={setLogo}
                hint="A transparent PNG works best. Without one, the Drone Show emblem is used." />
            )}
            {on("custom") && (
              <>
                <FilePick label="Custom formation" accept=".json,.csv,.png,.jpg,.jpeg" file={custom} onFile={setCustom}
                  hint='JSON {"points": [[x,y,z],…], "colors": [[r,g,b],…]}, CSV rows x,y,z[,r,g,b], or a silhouette image.' />
                {!custom && <Notice kind="warn">Custom is selected but no file is chosen — it will be skipped.</Notice>}
                {customError && <Notice kind="error">{customError}</Notice>}
              </>
            )}
            {on("text") && !s.text.trim() && <Notice>The Text formation shows “DRONE SHOW” until you enter a caption in Settings.</Notice>}
          </div>
        </Card>
      )}
    </div>
  );
}
