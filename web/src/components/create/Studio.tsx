/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
"use client";

import { useMemo, useState } from "react";
import { DEFAULT_SETTINGS, ShowSettings } from "@/lib/settings";
import { Button } from "../ui";
import { ExportPanel } from "./ExportPanel";
import { FormationPicker } from "./FormationPicker";
import { PhotoUpload } from "./PhotoUpload";
import { PreviewPlayer } from "./PreviewPlayer";
import { SettingsPanel } from "./SettingsPanel";
import { SoundPanel } from "./SoundPanel";

const STEPS = ["Photo", "Settings", "Formations", "Sound", "Preview", "Render"] as const;

export function Studio() {
  const [step, setStep] = useState(0);
  const [s, setS] = useState<ShowSettings>(DEFAULT_SETTINGS);
  const [photo, setPhoto] = useState<File | null>(null);
  const [logo, setLogo] = useState<File | null>(null);
  const [custom, setCustom] = useState<File | null>(null);
  const [music, setMusic] = useState<File | null>(null);
  const [photoInfo, setPhotoInfo] = useState<string | null>(null);
  const [customError, setCustomError] = useState<string | null>(null);

  const set = <K extends keyof ShowSettings>(k: K, v: ShowSettings[K]) => setS((p) => ({ ...p, [k]: v }));
  // "custom" without a file cannot be rendered — leave it out of what is previewed and sent
  const effective = useMemo<ShowSettings>(
    () => ({ ...s, formations: s.formations.filter((f) => f !== "custom" || (custom && !customError)) }),
    [s, custom, customError],
  );
  // the preview only needs the file; it reports parse errors itself
  const previewSettings = useMemo<ShowSettings>(
    () => ({ ...s, formations: s.formations.filter((f) => f !== "custom" || custom) }),
    [s, custom],
  );

  return (
    <div className="mx-auto grid w-full max-w-7xl gap-8 px-4 pb-20 pt-8 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(320px,440px)]">
      <div className="min-w-0 space-y-6">
        <nav aria-label="Steps">
          <ol className="flex flex-wrap gap-2">
            {STEPS.map((name, i) => (
              <li key={name}>
                <button type="button" onClick={() => setStep(i)} aria-current={i === step ? "step" : undefined}
                  className={`flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm transition ${i === step
                    ? "border-electric bg-electric/15 text-snow" : i < step ? "border-line text-electric-soft" : "border-line text-mist hover:text-snow"}`}>
                  <span className={`grid h-5 w-5 place-items-center rounded-full text-[11px] font-bold ${i === step ? "bg-electric text-ink-950" : "bg-ink-600"}`}>{i + 1}</span>
                  {name}
                </button>
              </li>
            ))}
          </ol>
        </nav>

        <div className="animate-fade-up" key={step}>
          {step === 0 && <PhotoUpload file={photo} onFile={setPhoto} info={photoInfo} />}
          {step === 1 && <SettingsPanel s={s} set={set} />}
          {step === 2 && (
            <FormationPicker s={s} setFormations={(f) => set("formations", f)} setTheme={(t) => set("theme", t)}
              logo={logo} setLogo={setLogo} custom={custom} setCustom={(f) => { setCustom(f); setCustomError(null); }} customError={customError} />
          )}
          {step === 3 && <SoundPanel s={s} setSound={(v) => set("sound", v)} music={music} setMusic={setMusic} />}
          {step === 4 && (
            <div className="glass rounded-2xl p-6">
              <h2 className="font-display text-lg font-semibold">5 · Preview</h2>
              <p className="mt-2 text-sm text-mist">
                The player on the {""}<span className="hidden lg:inline">right</span><span className="lg:hidden">page</span> plays your show in real time:
                scrub the timeline, pause, or restart. Change any setting and the preview rebuilds automatically.
              </p>
              <ul className="mt-4 space-y-1 text-sm text-mist">
                <li>• Phases: intro → launch → vortex → sphere → {effective.formations.length ? effective.formations.join(" → ") + " → " : ""}portrait reveal → finale</li>
                <li>• Fireworks: {s.fireworks ? "on, around the reveal" : "off"}</li>
                <li>• Caption: {s.text.trim() || "none"}</li>
              </ul>
            </div>
          )}
          {step === 5 && <ExportPanel s={effective} photo={photo} logo={effective.formations.includes("logo") ? logo : null}
            custom={effective.formations.includes("custom") ? custom : null} music={s.sound.enabled ? music : null} />}
        </div>

        <div className="flex justify-between">
          <Button variant="ghost" disabled={step === 0} onClick={() => setStep((v) => v - 1)}>← Back</Button>
          {step < STEPS.length - 1 && <Button onClick={() => setStep((v) => v + 1)}>Next: {STEPS[step + 1]} →</Button>}
        </div>
      </div>

      <aside className="lg:sticky lg:top-20 lg:self-start">
        <PreviewPlayer s={previewSettings} photo={photo} logo={logo} custom={custom} onPhotoInfo={setPhotoInfo}
          onCustomError={setCustomError} />
      </aside>
    </div>
  );
}
