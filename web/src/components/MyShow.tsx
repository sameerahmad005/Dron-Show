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
import { captionCloud, Preview, PREVIEW_MAX_DRONES } from "@/lib/engine/preview";
import { DEFAULT_SETTINGS } from "@/lib/settings";
import { ABOUT } from "@/lib/about";

/** Photo shown in the show. Replace the file in web/public/me/ to change it. */
export const MY_PHOTO = "/me/photo.jpg";
/** Soundtrack rendered by the Python engine for exactly this show (same 73 s timeline). */
export const MY_SOUND = "/me/soundtrack.mp3";
export const MY_TEXT = "SAMEER";
const ALL_SHAPES = ["spiral", "helix", "double_sphere", "heart", "star", "wave", "logo", "text"];
/** Cap on the canvas's longest side; below it the canvas matches the screen's real pixels so drones stay crisp. */
const MAX_LONG_SIDE = 1600;

/** The whole page is a live drone-show sky: the owner's photo and every shape, looping forever. */
export function MyShow() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const clock = useRef(0);
  const [error, setError] = useState<string | null>(null);
  const [soundOn, setSoundOn] = useState(false);

  // browsers only allow sound after the visitor interacts, so try autoplay and fall back to a button
  const toggleSound = () => {
    const a = audio.current;
    if (!a) return;
    if (!a.paused) { a.pause(); setSoundOn(false); return; }
    a.currentTime = clock.current;
    a.play().then(() => setSoundOn(true), () => setSoundOn(false));
  };

  useEffect(() => {
    const cv = canvas.current;
    if (!cv) return;
    let raf = 0, alive = true, show: Preview | null = null, bm: ImageBitmap | null = null, resizeTimer = 0;
    const a = new Audio(MY_SOUND);
    a.loop = true;
    a.preload = "auto";
    audio.current = a;

    // build (or rebuild after a resize) the show at the window's shape
    const build = () => {
      if (!bm) return;
      const vw = window.innerWidth, vh = window.innerHeight;
      const k = Math.min(MAX_LONG_SIDE / Math.max(vw, vh), window.devicePixelRatio || 1);
      const W = Math.round(vw * k), H = Math.round(vh * k);
      const U = Math.min(W, (H * 9) / 16);
      const s = DEFAULT_SETTINGS;
      const n = PREVIEW_MAX_DRONES;
      const caption = captionCloud(MY_TEXT, Math.round(n * 0.12), s.theme, W / (2 * U));
      const portrait = portraitCloud(bm, n - (caption ? caption.pos.length / 3 : 0), {
        color: s.color, bg: s.bg, brightness: s.brightness, contrast: s.contrast, detail: s.detail, darkCut: s.dark_cut, invert: s.invert,
      }).cloud;
      show = new Preview(cv, {
        drones: n, theme: s.theme, text: MY_TEXT, formations: ALL_SHAPES, duration: null, fireworks: true,
        portrait, caption, logo: null, custom: null, width: W, height: H, outro: "scatter", look: "led",
      });
    };
    const onResize = () => {
      clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(build, 250);
    };

    (async () => {
      try {
        const res = await fetch(MY_PHOTO);
        if (!res.ok) throw new Error(`Photo not found at ${MY_PHOTO}`);
        bm = await createImageBitmap(await res.blob());
        if (!alive) return;
        build();
        window.addEventListener("resize", onResize);
        // optional ?t=<seconds> to start part-way through
        clock.current = Math.max(0, Number(new URLSearchParams(window.location.search).get("t")) || 0);
        let last = performance.now();
        const tick = (now: number) => {
          let t = clock.current;
          // the soundtrack is the clock while it plays, so drones and sound stay in sync
          if (!a.paused) t = a.currentTime;
          else t += Math.min(0.1, (now - last) / 1000);
          last = now;
          if (show) {
            if (t >= show.duration) t %= show.duration; // loop
            show.render(t);
          }
          clock.current = t;
          raf = requestAnimationFrame(tick);
        };
        raf = requestAnimationFrame(tick);
        a.currentTime = clock.current;
        a.play().then(() => alive && setSoundOn(true), () => undefined);
      } catch (e) {
        setError((e as Error).message);
      }
    })();
    return () => {
      alive = false;
      cancelAnimationFrame(raf);
      clearTimeout(resizeTimer);
      window.removeEventListener("resize", onResize);
      a.pause();
    };
  }, []);

  return (
    <>
      <canvas ref={canvas} className="fixed inset-0 z-0 h-screen w-screen" aria-label="Live drone light show" role="img" />
      <section className="relative z-10 flex flex-1 flex-col justify-between px-6 py-8 sm:px-10">
        <div className="max-w-md animate-fade-up">
          <p className="text-xs uppercase tracking-[0.3em] text-mist">Live drone light show</p>
          <h1 className="mt-2 font-display text-3xl font-bold tracking-tight text-snow sm:text-4xl">{ABOUT.owner}</h1>
        </div>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      </section>
      <button type="button" onClick={toggleSound} aria-label={soundOn ? "Mute sound" : "Play sound"}
        className="fixed bottom-6 right-6 z-40 rounded-full border border-line bg-black/60 px-4 py-2 text-sm text-snow backdrop-blur hover:bg-black/80">
        {soundOn ? "🔊 Sound on" : "🔇 Tap for sound"}
      </button>
    </>
  );
}
