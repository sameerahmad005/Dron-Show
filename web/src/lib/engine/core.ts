/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
/** Math, RNG, timeline and assignment shared by the browser preview (mirrors the Python engine). */

export type RNG = () => number;

export function mulberry32(seed: number): RNG {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function gauss(r: RNG): number {
  const u = Math.max(r(), 1e-9);
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * r());
}

export const clamp = (x: number, a: number, b: number) => (x < a ? a : x > b ? b : x);
export const sstep = (x: number) => {
  const v = clamp(x, 0, 1);
  return v * v * v * (v * (v * 6 - 15) + 10);
};

export function hexToRgb(hex: string): [number, number, number] {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!m) return [0.3, 0.64, 1];
  const v = parseInt(m[1], 16);
  return [((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255];
}

// ------------------------------------------------------------------ timeline
export type Style = "launch" | "swirl" | "burst" | "morph" | "cascade";
export interface Segment {
  formation: string;
  start: number;
  transition: number;
  style: Style;
  label: string;
  tlabel: string;
}
export interface CamKey {
  t: number;
  yaw: number;
  pitch: number;
  dist: number;
  ty: number;
}
export interface Win {
  start: number;
  end: number;
}
export interface Timeline {
  segments: Segment[];
  duration: number;
  camera: CamKey[];
  fireworks: Win[];
  sparkles: Win[];
  shimmerAfter: number | null;
  bpm: number;
}

const seg = (formation: string, start: number, transition: number, style: Style, label: string, tlabel?: string): Segment => ({
  formation, start, transition, style, label, tlabel: tlabel ?? `${formation}_forming`,
});
const cam = (t: number, yaw: number, pitch: number, dist: number, ty: number): CamKey => ({ t, yaw, pitch, dist, ty });

/** Same rules as droneshow.timeline.default_timeline. */
export function defaultTimeline(extras: string[], caption: boolean, duration: number | null, fireworks: boolean): Timeline {
  const segments: Segment[] = [
    seg("ground", 0, 0, "morph", "intro"),
    seg("vortex", 3, 4, "launch", "vortex", "launch"),
    seg("sphere", 11, 4, "swirl", "sphere", "sphere_forming"),
  ];
  const camera: CamKey[] = [
    cam(0, 0, -0.04, 2.6, 0), cam(3, 0, -0.03, 2.6, 0), cam(7, 0.1, 0.02, 2.45, 0),
    cam(11, -0.12, 0.05, 2.35, 0.02), cam(15, 0, 0.02, 2.05, 0.03), cam(19, 0.08, 0, 2.15, 0.03),
  ];
  const styles: Style[] = ["burst", "cascade", "morph", "swirl"];
  let t = 19;
  extras.forEach((name, i) => {
    segments.push(seg(name, t, 3, styles[i % 4], name));
    camera.push(cam(t + 3, 0.12 * (i % 2 ? -1 : 1), 0.03, 2.2, 0.03));
    t += 5;
  });
  segments.push(seg("portrait", t, 5, "cascade", "reveal", "portrait_forming"));
  segments.push(seg(caption ? "caption" : "portrait", t + 11, caption ? 1.8 : 0, "morph", "finale", "finale"));
  camera.push(cam(t + 5, 0, 0, 2.3, 0.03), cam(t + 8, 0.1, 0.02, 2.25, 0.03), cam(t + 11, -0.06, 0, 2.3, 0.03),
    cam(t + 14, 0, -0.03, 2.75, 0));
  const total = 33 + (t - 19);
  let tl: Timeline = {
    segments, duration: total, camera,
    fireworks: fireworks ? [{ start: t + 5, end: t + 11.6 }] : [],
    sparkles: [{ start: t + 1, end: t + 9 }],
    shimmerAfter: t + 5,
    bpm: 96,
  };
  if (duration && Math.abs(duration - total) > 1e-6) {
    const f = duration / total;
    tl = {
      ...tl,
      duration,
      segments: tl.segments.map((s) => ({ ...s, start: s.start * f, transition: s.transition * f })),
      camera: tl.camera.map((c) => ({ ...c, t: c.t * f })),
      fireworks: tl.fireworks.map((w) => ({ start: w.start * f, end: w.end * f })),
      sparkles: tl.sparkles.map((w) => ({ start: w.start * f, end: w.end * f })),
      shimmerAfter: tl.shimmerAfter === null ? null : tl.shimmerAfter * f,
    };
  }
  return tl;
}

export interface Phase {
  index: number;
  name: string;
  transitioning: boolean;
  progress: number;
}

export function phaseAt(tl: Timeline, t: number): Phase {
  let k = 0;
  tl.segments.forEach((s, i) => {
    if (t >= s.start) k = i;
  });
  const s = tl.segments[k];
  const end = k + 1 < tl.segments.length ? tl.segments[k + 1].start : tl.duration;
  if (k > 0 && s.transition > 0 && t < s.start + s.transition) {
    return { index: k, name: s.tlabel, transitioning: true, progress: (t - s.start) / s.transition };
  }
  const h0 = s.start + (k > 0 ? s.transition : 0);
  return { index: k, name: s.label, transitioning: false, progress: clamp((t - h0) / Math.max(end - h0, 1e-6), 0, 1) };
}

export function windowAmount(ws: Win[], t: number, ramp = 0.6): number {
  let a = 0;
  for (const w of ws) {
    if (t > w.start - ramp && t < w.end + ramp) {
      a = Math.max(a, Math.max(0, Math.min(1, (t - w.start + ramp) / ramp, (w.end + ramp - t) / ramp)));
    }
  }
  return a;
}

// ------------------------------------------------------------------ assignment
/** Recursive coordinate bisection on normalised clouds; perm[i] = target index for drone i. */
export function match(A: Float32Array, B: Float32Array, n: number): Int32Array {
  const perm = new Int32Array(n);
  if (n === 0) return perm;
  const norm = (P: Float32Array) => {
    const mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < n; i++) for (let c = 0; c < 3; c++) {
      const v = P[i * 3 + c];
      if (v < mn[c]) mn[c] = v;
      if (v > mx[c]) mx[c] = v;
    }
    const s = Math.max(mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2], 1e-9);
    const out = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) for (let c = 0; c < 3; c++) out[i * 3 + c] = (P[i * 3 + c] - (mn[c] + mx[c]) / 2) / s;
    return out;
  };
  const a = norm(A), b = norm(B);
  const stack: [Int32Array, Int32Array][] = [[Int32Array.from({ length: n }, (_, i) => i), Int32Array.from({ length: n }, (_, i) => i)]];
  while (stack.length) {
    const [ia, ib] = stack.pop()!;
    const m = ia.length;
    let best = 0, bestExt = -1;
    for (let c = 0; c < 3; c++) {
      let lo = Infinity, hi = -Infinity, lo2 = Infinity, hi2 = -Infinity;
      for (let i = 0; i < m; i++) {
        const v = a[ia[i] * 3 + c], w = b[ib[i] * 3 + c];
        if (v < lo) lo = v; if (v > hi) hi = v; if (w < lo2) lo2 = w; if (w > hi2) hi2 = w;
      }
      const e = hi - lo + hi2 - lo2;
      if (e > bestExt) { bestExt = e; best = c; }
    }
    const sa = Array.from(ia).sort((x, y) => a[x * 3 + best] - a[y * 3 + best]);
    const sb = Array.from(ib).sort((x, y) => b[x * 3 + best] - b[y * 3 + best]);
    if (m <= 8) {
      for (let i = 0; i < m; i++) perm[sa[i]] = sb[i];
      continue;
    }
    const h = m >> 1;
    stack.push([Int32Array.from(sa.slice(0, h)), Int32Array.from(sb.slice(0, h))]);
    stack.push([Int32Array.from(sa.slice(h)), Int32Array.from(sb.slice(h))]);
  }
  return perm;
}
