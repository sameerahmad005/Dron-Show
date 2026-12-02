/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { loadCustomFormation } from "@/lib/engine/custom";
import { loadBitmap, portraitCloud } from "@/lib/engine/photo";
import { captionCloud, Preview, PREVIEW_MAX_DRONES, previewSize } from "@/lib/engine/preview";
import { ShowSettings } from "@/lib/settings";

const PHASE_LABELS: Record<string, string> = {
  intro: "Intro", launch: "Launch", vortex: "Vortex", sphere_forming: "Sphere forming", sphere: "Sphere",
  portrait_forming: "Portrait forming", reveal: "Reveal", finale: "Finale",
};
const label = (p: string) => PHASE_LABELS[p] ?? p.replace(/_forming$/, " forming").replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

export function PreviewPlayer({ s, photo, logo, custom, onPhotoInfo, onCustomError }: {
  s: ShowSettings;
  photo: File | null;
  logo: File | null;
  custom: File | null;
  onPhotoInfo: (msg: string | null) => void;
  onCustomError: (msg: string | null) => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const show = useRef<Preview | null>(null);
  const t = useRef(0);
  const playing = useRef(true);
  const [isPlaying, setIsPlaying] = useState(true);
  const [ui, setUi] = useState({ t: 0, d: 33, phase: "intro" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // decoded assets
  const [photoDec, setPhotoDec] = useState<{ src: File; bm: ImageBitmap } | null>(null);
  const [logoDec, setLogoDec] = useState<{ src: File; bm: ImageBitmap } | null>(null);
  useEffect(() => {
    if (!photo) return;
    let live = true;
    loadBitmap(photo).then((bm) => live && setPhotoDec({ src: photo, bm }), (e: Error) => live && setError(e.message));
    return () => { live = false; };
  }, [photo]);
  useEffect(() => {
    if (!logo) return;
    let live = true;
    loadBitmap(logo).then((bm) => live && setLogoDec({ src: logo, bm }), () => undefined);
    return () => { live = false; };
  }, [logo]);
  const photoBm = photo && photoDec?.src === photo ? photoDec.bm : null;
  const logoBm = logo && logoDec?.src === logo ? logoDec.bm : null;

  // (re)build the show when anything that changes it changes; debounced for sliders
  const key = JSON.stringify([s.drones, s.theme, s.text, s.formations, s.duration, s.fireworks, s.color, s.bg, s.brightness,
    s.contrast, s.detail, s.dark_cut, s.invert, s.resolution]);
  useEffect(() => {
    const cv = canvas.current;
    if (!cv) return;
    let cancelled = false;
    setBusy(true);
    const timer = setTimeout(async () => {
      try {
        setError(null);
        const n = Math.min(PREVIEW_MAX_DRONES, s.drones);
        const [W, H] = previewSize(s.resolution);
        const U = Math.min(W, (H * 9) / 16);
        const capN = s.text.trim() ? Math.round(n * 0.12) : 0;
        const caption = capN ? captionCloud(s.text.trim(), capN, s.theme, W / (2 * U)) : null;
        let portrait = null;
        if (photoBm) {
          const r = portraitCloud(photoBm, n - (caption ? caption.pos.length / 3 : 0), {
            color: s.color, bg: s.bg, brightness: s.brightness, contrast: s.contrast, detail: s.detail, darkCut: s.dark_cut, invert: s.invert,
          });
          portrait = r.cloud;
          onPhotoInfo(r.note);
        } else onPhotoInfo(null);
        let customCloud = null;
        if (custom && s.formations.includes("custom")) {
          try {
            customCloud = await loadCustomFormation(custom, n, s.theme);
            onCustomError(null);
          } catch (e) {
            onCustomError((e as Error).message);
          }
        } else onCustomError(null);
        if (cancelled) return;
        show.current = new Preview(cv, {
          drones: n, theme: s.theme, text: s.text, formations: s.formations, duration: s.duration, fireworks: s.fireworks,
          portrait, caption, logo: logoBm, custom: customCloud, width: W, height: H,
        });
        t.current = Math.min(t.current, show.current.duration);
      } catch (e) {
        setError(`Preview failed: ${(e as Error).message}`);
      } finally {
        if (!cancelled) setBusy(false);
      }
    }, 220);
    return () => { cancelled = true; clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` captures every setting the preview depends on
  }, [key, photoBm, logoBm, custom]);

  // animation loop
  useEffect(() => {
    let raf = 0, last = performance.now(), lastUi = 0, first = true;
    const tick = (now: number) => {
      if (first) {
        first = false;
        if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
          playing.current = false;
          setIsPlaying(false);
        }
      }
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      const sh = show.current;
      if (sh) {
        if (playing.current) {
          t.current += dt;
          if (t.current >= sh.duration) { t.current = sh.duration; playing.current = false; setIsPlaying(false); }
        }
        sh.render(t.current);
        if (now - lastUi > 100) {
          lastUi = now;
          setUi({ t: t.current, d: sh.duration, phase: sh.phase(t.current).name });
        }
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);

  const toggle = useCallback(() => {
    const sh = show.current;
    if (sh && t.current >= sh.duration) t.current = 0;
    playing.current = !playing.current;
    setIsPlaying(playing.current);
  }, []);
  const restart = () => { t.current = 0; playing.current = true; setIsPlaying(true); };

  const [W, H] = previewSize(s.resolution);
  return (
    <div className="glass overflow-hidden rounded-2xl">
      <div className="relative bg-black" style={{ aspectRatio: `${W} / ${H}`, width: `min(100%, calc(70vh * ${W / H}))`, margin: "0 auto" }}>
        <canvas ref={canvas} width={W} height={H} className="h-full w-full" aria-label="Drone show preview" role="img" />
        <div className="pointer-events-none absolute left-3 top-3 rounded-full bg-black/50 px-3 py-1 text-xs font-medium text-snow backdrop-blur">
          {label(ui.phase)}
        </div>
        {!photo && (
          <div className="pointer-events-none absolute inset-x-0 bottom-4 text-center text-xs text-mist">Upload a photo to see your portrait</div>
        )}
        {busy && <div className="absolute right-3 top-3 rounded-full bg-black/50 px-3 py-1 text-xs text-mist">Building…</div>}
      </div>
      <div className="space-y-2 p-4">
        <input type="range" aria-label="Seek" className="w-full" min={0} max={ui.d} step={0.05} value={ui.t}
          onChange={(e) => { t.current = Number(e.target.value); setUi((u) => ({ ...u, t: t.current })); }} />
        <div className="flex items-center gap-2">
          <button type="button" onClick={toggle} className="rounded-lg border border-line px-3 py-1.5 text-sm hover:border-electric/60" aria-label={isPlaying ? "Pause" : "Play"}>
            {isPlaying ? "❚❚ Pause" : "▶ Play"}
          </button>
          <button type="button" onClick={restart} className="rounded-lg border border-line px-3 py-1.5 text-sm hover:border-electric/60">↺ Restart</button>
          <span className="ml-auto font-mono text-xs text-mist tabular-nums">{ui.t.toFixed(1)} / {ui.d.toFixed(1)} s</span>
        </div>
        <p className="text-xs text-mist">
          Silent real-time preview with up to {PREVIEW_MAX_DRONES.toLocaleString()} drones. The exported MP4 is rendered by the full engine with
          every drone, bloom, depth and the synchronized soundtrack.
        </p>
        {error && <p role="alert" className="text-xs text-danger">{error}</p>}
      </div>
    </div>
  );
}
