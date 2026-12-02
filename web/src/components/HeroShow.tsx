/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
"use client";

import { useEffect, useRef } from "react";
import { Preview } from "@/lib/engine/preview";

/** Looping live render of the engine's formations for the landing page. */
export function HeroShow() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const cv = ref.current;
    if (!cv) return;
    const show = new Preview(cv, {
      drones: 1800, theme: "#4da3ff", text: "", formations: ["spiral", "heart", "double_sphere", "star", "helix"], duration: null,
      fireworks: false, portrait: null, caption: null, logo: null, custom: null, width: 360, height: 640, seed: 3,
    });
    const end = show.tl.segments.find((s) => s.formation === "portrait")?.start ?? show.duration;
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    let raf = 0, t = 3.2;
    const t0 = performance.now();
    const tick = (now: number) => {
      t = reduce ? 16 : 3.2 + (((now - t0) / 1000) % (end - 3.2));
      show.render(t);
      if (!reduce) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);
  return <canvas ref={ref} width={360} height={640} className="h-full w-full" aria-label="Animated drone formations" role="img" />;
}
