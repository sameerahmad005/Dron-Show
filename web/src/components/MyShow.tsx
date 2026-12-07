/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
"use client";

import { useEffect, useRef, useState } from "react";
import { portraitCloud } from "@/lib/engine/photo";
import { captionCloud, Preview, PREVIEW_MAX_DRONES, previewSize } from "@/lib/engine/preview";
import { DEFAULT_SETTINGS } from "@/lib/settings";

/** Photo shown in the show. Replace the file in web/public/me/ to change it. */
export const MY_PHOTO = "/me/photo.jpg";
export const MY_TEXT = "SAMEER";
const ALL_SHAPES = ["spiral", "helix", "double_sphere", "heart", "star", "wave", "logo", "text"];

/** Full-screen live drone show of the owner's photo with every shape, looping forever. */
export function MyShow() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [size, setSize] = useState<[number, number] | null>(null);

  useEffect(() => {
    const cv = canvas.current;
    if (!cv) return;
    let raf = 0, alive = true;
    (async () => {
      try {
        const res = await fetch(MY_PHOTO);
        if (!res.ok) throw new Error(`Photo not found at ${MY_PHOTO}`);
        const bm = await createImageBitmap(await res.blob());
        if (!alive) return;
        const landscape = window.innerWidth > window.innerHeight;
        const [W, H] = previewSize(landscape ? "1920x1080" : "1080x1920", 900);
        setSize([W, H]);
        const U = Math.min(W, (H * 9) / 16);
        const s = DEFAULT_SETTINGS;
        const n = PREVIEW_MAX_DRONES;
        const caption = captionCloud(MY_TEXT, Math.round(n * 0.12), s.theme, W / (2 * U));
        const portrait = portraitCloud(bm, n - (caption ? caption.pos.length / 3 : 0), {
          color: s.color, bg: s.bg, brightness: s.brightness, contrast: s.contrast, detail: s.detail, darkCut: s.dark_cut, invert: s.invert,
        }).cloud;
        const show = new Preview(cv, {
          drones: n, theme: s.theme, text: MY_TEXT, formations: ALL_SHAPES, duration: null, fireworks: true,
          portrait, caption, logo: null, custom: null, width: W, height: H,
        });
        // optional ?t=<seconds> to start part-way through
        let t = Math.max(0, Number(new URLSearchParams(window.location.search).get("t")) || 0), last = performance.now();
        const tick = (now: number) => {
          t += Math.min(0.1, (now - last) / 1000);
          last = now;
          if (t >= show.duration) t = 0; // loop
          show.render(t);
          raf = requestAnimationFrame(tick);
        };
        raf = requestAnimationFrame(tick);
      } catch (e) {
        setError((e as Error).message);
      }
    })();
    return () => { alive = false; cancelAnimationFrame(raf); };
  }, []);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black">
      <canvas ref={canvas} className="max-h-full max-w-full" style={size ? { aspectRatio: `${size[0]} / ${size[1]}`, height: "100%" } : undefined}
        aria-label="Drone show" role="img" />
      {error && <p role="alert" className="absolute text-sm text-danger">{error}</p>}
    </div>
  );
}
