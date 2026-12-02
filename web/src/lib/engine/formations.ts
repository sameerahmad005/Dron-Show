/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
/** Browser versions of the drone formations (same shapes and colours as the Python engine). */
import { gauss, RNG } from "./core";

export interface Cloud {
  pos: Float32Array; // k*3
  col: Float32Array; // k*3
  bri: Float32Array; // k
  spacing: number;
}

export interface Ctx {
  n: number;
  rng: RNG;
  halfW: number;
  halfH: number;
  theme: [number, number, number];
  portrait: Cloud | null;
  caption: Cloud | null;
  text: string;
  logo: ImageBitmap | HTMLImageElement | null;
  custom: Cloud | null;
}

const WHITE: [number, number, number] = [0.95, 0.96, 1];
const GOLD: [number, number, number] = [1, 0.78, 0.38];

export class Formation {
  base: Float32Array;
  col: Float32Array;
  bri: Float32Array;
  out: Float32Array;
  extra: Record<string, Float32Array> = {};
  constructor(public name: string, public n: number) {
    this.base = new Float32Array(n * 3);
    this.col = new Float32Array(n * 3).fill(1);
    this.bri = new Float32Array(n).fill(0.75);
    this.out = new Float32Array(n * 3);
  }
  // default motion: static base with optional spin/tilt
  spin = 0;
  tilt = 0;
  positions(t: number): Float32Array {
    const a = this.spin * t, ca = Math.cos(a), sa = Math.sin(a), ct = Math.cos(this.tilt), st = Math.sin(this.tilt);
    const b = this.base, o = this.out;
    for (let i = 0; i < this.n; i++) {
      const x = b[i * 3], y = b[i * 3 + 1], z = b[i * 3 + 2];
      const nx = x * ca + z * sa, nz = -x * sa + z * ca;
      o[i * 3] = nx;
      o[i * 3 + 1] = y * ct - nz * st + 0.03 * (this.tilt ? 1 : 0);
      o[i * 3 + 2] = y * st + nz * ct;
    }
    return o;
  }
  colors(): Float32Array {
    return this.col;
  }
  permute(p: Int32Array) {
    const pf = (arr: Float32Array, stride: number) => {
      const c = arr.slice();
      for (let i = 0; i < this.n; i++) for (let k = 0; k < stride; k++) arr[i * stride + k] = c[p[i] * stride + k];
    };
    pf(this.base, 3);
    pf(this.col, 3);
    pf(this.bri, 1);
    for (const k in this.extra) pf(this.extra[k], 1);
  }
  /** Fill n slots from a cloud; extra slots become hidden drones parked behind visible ones. */
  setCloud(c: Cloud, rng: RNG) {
    const k = c.pos.length / 3;
    const n = this.n;
    if (k === 0) {
      this.bri.fill(0);
      return;
    }
    let idx: number[];
    if (k >= n) {
      idx = Array.from({ length: k }, (_, i) => i);
      for (let i = k - 1; i > 0; i--) {
        const j = Math.floor(rng() * (i + 1));
        [idx[i], idx[j]] = [idx[j], idx[i]];
      }
      idx = idx.slice(0, n);
    } else {
      idx = Array.from({ length: n }, (_, i) => (i < k ? i : -1 - Math.floor(rng() * k)));
    }
    for (let i = 0; i < n; i++) {
      const hidden = idx[i] < 0;
      const s = hidden ? -1 - idx[i] : idx[i];
      for (let c3 = 0; c3 < 3; c3++) {
        this.base[i * 3 + c3] = c.pos[s * 3 + c3] + (hidden && c3 === 2 ? 0.12 : 0);
        this.col[i * 3 + c3] = c.col[s * 3 + c3];
      }
      this.bri[i] = hidden ? 0 : c.bri[s];
    }
  }
}

function fib(n: number, r: number, out: Float32Array, off = 0) {
  for (let i = 0; i < n; i++) {
    const phi = Math.acos(1 - (2 * (i + 0.5)) / n);
    const th = Math.PI * (1 + Math.sqrt(5)) * (i + 0.5);
    out[(off + i) * 3] = Math.sin(phi) * Math.cos(th) * r;
    out[(off + i) * 3 + 1] = Math.cos(phi) * r;
    out[(off + i) * 3 + 2] = Math.sin(phi) * Math.sin(th) * r;
  }
}

/** Sample a 2-D mask (alpha > 127) on a hex lattice, fitted to w x h world units, ~target points. */
export function maskCloud(mask: Uint8ClampedArray, mw: number, mh: number, target: number, w: number, h: number,
  color: (x: number, y: number) => [number, number, number], cy = 0.03): Cloud {
  const sample = (s: number) => {
    const pts: number[] = [];
    const dy = s * 0.866;
    for (let j = 0, y = 0; y < mh - 1; j++, y = j * dy) {
      for (let x = (j % 2) * s * 0.5; x < mw - 1; x += s) {
        if (mask[(Math.floor(y) * mw + Math.floor(x)) * 4 + 3] > 127) pts.push(x, y);
      }
    }
    return pts;
  };
  let lo = 0.5, hi = Math.max(mw, mh);
  for (let it = 0; it < 22; it++) {
    const mid = (lo + hi) / 2;
    if (sample(mid).length / 2 > target) lo = mid;
    else hi = mid;
  }
  const pts = sample(hi);
  const k = pts.length / 2;
  const sc = Math.min(h / mh, w / mw);
  const pos = new Float32Array(k * 3), col = new Float32Array(k * 3), bri = new Float32Array(k).fill(0.75);
  for (let i = 0; i < k; i++) {
    const x = (pts[i * 2] - mw / 2) * sc, y = -(pts[i * 2 + 1] - mh / 2) * sc + cy;
    pos[i * 3] = x;
    pos[i * 3 + 1] = y;
    const c = color(x, y);
    col.set(c, i * 3);
  }
  return { pos, col, bri, spacing: hi * sc };
}

function canvasMask(size: number, draw: (g: CanvasRenderingContext2D, s: number) => void) {
  const cv = document.createElement("canvas");
  cv.width = cv.height = size;
  const g = cv.getContext("2d", { willReadFrequently: true })!;
  draw(g, size);
  return g.getImageData(0, 0, size, size).data;
}

export function textMask(text: string): { data: Uint8ClampedArray; w: number; h: number } | null {
  const cv = document.createElement("canvas");
  const g = cv.getContext("2d", { willReadFrequently: true })!;
  const font = "700 120px system-ui, Arial, sans-serif";
  g.font = font;
  const w = Math.ceil(g.measureText(text).width) + 20;
  if (w <= 20) return null;
  cv.width = w;
  cv.height = 150;
  g.font = font;
  g.fillStyle = "#fff";
  g.textBaseline = "middle";
  g.fillText(text, 10, 75);
  return { data: g.getImageData(0, 0, w, 150).data, w, h: 150 };
}

export function drawEmblem(g: CanvasRenderingContext2D, s: number) {
  g.strokeStyle = g.fillStyle = "#fff";
  const c = s / 2, k = s / 512;
  g.lineWidth = 26 * k;
  g.beginPath();
  g.arc(c, c, c - 29 * k, 0, Math.PI * 2);
  g.stroke();
  for (const [dx, dy] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
    const x = c + dx * 118 * k, y = c + dy * 118 * k;
    g.lineWidth = 26 * k;
    g.beginPath();
    g.moveTo(c, c);
    g.lineTo(x, y);
    g.stroke();
    g.lineWidth = 18 * k;
    g.beginPath();
    g.arc(x, y, 62 * k, 0, Math.PI * 2);
    g.stroke();
    g.beginPath();
    g.arc(x, y, 14 * k, 0, Math.PI * 2);
    g.fill();
  }
  g.fillRect(c - 60 * k, c - 46 * k, 120 * k, 92 * k);
}

export function makeFormation(name: string, ctx: Ctx): Formation {
  const { n, rng, theme: T } = ctx;
  const f = new Formation(name, n);
  const setCol = (i: number, c: [number, number, number]) => f.col.set(c, i * 3);
  const mix = (a: number[], b: number[], k: number): [number, number, number] =>
    [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];

  switch (name) {
    case "ground": {
      for (let i = 0; i < n; i++) {
        f.base[i * 3] = (rng() * 2 - 1) * Math.min(ctx.halfW * 0.95, 1.6);
        f.base[i * 3 + 1] = -ctx.halfH * 1.12;
        f.base[i * 3 + 2] = rng() * 0.7 - 0.15;
        setCol(i, [1, 0.45, 0.35]);
        f.bri[i] = 0.06;
      }
      return f;
    }
    case "vortex": {
      const h = new Float32Array(n), r = new Float32Array(n), th = new Float32Array(n), ph = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        h[i] = Math.pow(rng(), 0.85);
        r[i] = Math.abs(0.05 + 0.4 * Math.pow(h[i], 1.25) + gauss(rng) * 0.025);
        th[i] = rng() * Math.PI * 2;
        ph[i] = rng() * Math.PI * 2;
        const m = rng();
        setCol(i, m < 0.45 ? T : m < 0.8 ? mix(T, WHITE, 0.5) : WHITE);
        f.bri[i] = 0.45 + 0.25 * rng();
      }
      f.extra = { h, r, th, ph };
      f.positions = (t: number) => {
        const o = f.out, { h, r, th, ph } = f.extra;
        for (let i = 0; i < n; i++) {
          const a = th[i] + (0.65 / (0.12 + r[i])) * t;
          o[i * 3] = r[i] * Math.cos(a) + 0.1 * Math.sin(0.5 * t) * h[i];
          o[i * 3 + 1] = -0.42 + 0.86 * h[i] + 0.03 * Math.sin(1.7 * t + ph[i]);
          o[i * 3 + 2] = r[i] * Math.sin(a);
        }
        return o;
      };
      f.base.set(f.positions(0));
      return f;
    }
    case "sphere": {
      fib(n, 0.36, f.base);
      for (let i = 0; i < n; i++) {
        const lat = (f.base[i * 3 + 1] / 0.36 + 1) / 2;
        const band = Math.abs(Math.sin(Math.acos(Math.max(-1, Math.min(1, f.base[i * 3 + 1] / 0.36))) * 6)) > 0.93;
        setCol(i, band ? GOLD : mix(T, WHITE, 0.35 + 0.4 * lat));
        f.bri[i] = 0.55;
      }
      f.spin = 0.75;
      f.tilt = 0.32;
      return f;
    }
    case "double_sphere": {
      const ni = Math.floor(n * 0.34);
      fib(ni, 0.19, f.base, 0);
      fib(n - ni, 0.38, f.base, ni);
      for (let i = 0; i < n; i++) {
        setCol(i, i < ni ? GOLD : T);
        f.bri[i] = i < ni ? 0.75 : 0.55;
      }
      f.positions = (t: number) => {
        const o = f.out;
        for (let i = 0; i < n; i++) {
          const inner = i < ni;
          const a = inner ? -1.1 * t : 0.8 * t, tl = inner ? -0.4 : 0.5;
          const x = f.base[i * 3], y = f.base[i * 3 + 1], z = f.base[i * 3 + 2];
          const nx = x * Math.cos(a) + z * Math.sin(a), nz = -x * Math.sin(a) + z * Math.cos(a);
          o[i * 3] = nx;
          o[i * 3 + 1] = y * Math.cos(tl) - nz * Math.sin(tl) + 0.03;
          o[i * 3 + 2] = y * Math.sin(tl) + nz * Math.cos(tl);
        }
        return o;
      };
      return f;
    }
    case "spiral": {
      for (let i = 0; i < n; i++) {
        const u = Math.pow(rng(), 0.7), arm = Math.floor(rng() * 3);
        const ang = u * 3.6 * Math.PI + (arm * 2 * Math.PI) / 3, rad = 0.03 + 0.44 * u, j = 0.018 + 0.02 * u;
        f.base[i * 3] = rad * Math.cos(ang) + gauss(rng) * j;
        f.base[i * 3 + 1] = gauss(rng) * (0.012 * (1 - u) + 0.004);
        f.base[i * 3 + 2] = rad * Math.sin(ang) + gauss(rng) * j;
        setCol(i, mix([1, 0.9, 0.7], T, Math.min(1, u * 1.4)));
        f.bri[i] = 0.8 - 0.3 * u;
      }
      f.spin = 0.45;
      f.tilt = 0.95;
      return f;
    }
    case "helix": {
      const nr = Math.floor(n * 0.3), nb = n - nr;
      for (let i = 0; i < nb; i++) {
        const u = (i + 0.5) / nb, s = i % 2, a = u * 6 * Math.PI + s * Math.PI;
        f.base.set([0.17 * Math.cos(a), u - 0.5, 0.17 * Math.sin(a)], i * 3);
        setCol(i, s ? [0.72, 0.45, 1] : T);
        f.bri[i] = 1;
      }
      for (let i = nb; i < n; i++) {
        const k = Math.floor(rng() * 24), s = rng(), u = (k + 0.5) / 24, a = u * 6 * Math.PI;
        const x0 = 0.17 * Math.cos(a), z0 = 0.17 * Math.sin(a);
        f.base.set([x0 + (-2 * x0) * s, u - 0.5, z0 + (-2 * z0) * s], i * 3);
        setCol(i, s < 0.5 ? GOLD : WHITE);
        f.bri[i] = 0.75;
      }
      f.spin = 0.9;
      return f;
    }
    case "heart":
    case "star":
    case "logo": {
      const res = 220;
      const data = canvasMask(res, (g, s) => {
        g.fillStyle = "#fff";
        if (name === "heart") {
          for (let y = 0; y < s; y++) for (let x = 0; x < s; x++) {
            const X = (x / s - 0.5) * 2.6, Y = -(y / s - 0.5) * 2.6 + 0.15;
            if (Math.pow(X * X + Y * Y - 1, 3) - X * X * Y * Y * Y <= 0) g.fillRect(x, y, 1, 1);
          }
        } else if (name === "star") {
          g.beginPath();
          for (let k = 0; k < 10; k++) {
            const r = (k % 2 ? 0.2 : 0.48) * s, a = -Math.PI / 2 + (k * Math.PI) / 5;
            g.lineTo(s / 2 + r * Math.cos(a), s / 2 + r * Math.sin(a));
          }
          g.fill();
        } else if (ctx.logo) {
          const lw = ctx.logo.width, lh = ctx.logo.height, sc = Math.min(s / lw, s / lh);
          g.drawImage(ctx.logo, (s - lw * sc) / 2, (s - lh * sc) / 2, lw * sc, lh * sc);
        } else drawEmblem(g, s);
      });
      const size = name === "heart" ? [0.82, 0.74] : [0.86, 0.86];
      const cl = maskCloud(data, res, res, n, size[0], size[1], (x, y) => {
        if (name === "heart") return mix([0.92, 0.12, 0.3], [1, 0.42, 0.62], Math.min(1, Math.max(0, (y + 0.35) / 0.7)));
        if (name === "star") return mix([1, 0.95, 0.8], GOLD, Math.min(1, Math.hypot(x, y - 0.03) / 0.4));
        return T;
      });
      f.setCloud(cl, rng);
      if (name === "star") f.spin = 0.6;
      else {
        const amp = name === "logo" ? 0.3 : 0.35, w = name === "logo" ? 0.45 : 0.6;
        const base = f.positions.bind(f);
        f.positions = (t: number) => {
          f.spin = (amp * Math.sin(w * t)) / Math.max(t, 1e-3);
          return base(t);
        };
      }
      return f;
    }
    case "wave": {
      const cols = Math.max(1, Math.floor(Math.sqrt(n * 1.6))), rows = Math.max(1, Math.ceil(n / cols));
      for (let i = 0; i < n; i++) {
        f.base[i * 3] = -0.6 + (1.2 * (i % cols)) / Math.max(cols - 1, 1);
        f.base[i * 3 + 2] = -0.4 + (0.8 * Math.floor(i / cols)) / Math.max(rows - 1, 1);
        setCol(i, T);
        f.bri[i] = 0.7;
      }
      f.positions = (t: number) => {
        const o = f.out, c = Math.cos(0.55), s = Math.sin(0.55);
        for (let i = 0; i < n; i++) {
          const x = f.base[i * 3], z = f.base[i * 3 + 2];
          const y = 0.07 * Math.sin(7 * x - 2.2 * t) + 0.04 * Math.sin(9 * z + 1.3 * t) + 0.02 * Math.sin(13 * (x + z) - 3 * t);
          o[i * 3] = x;
          o[i * 3 + 1] = y * c - z * s;
          o[i * 3 + 2] = y * s + z * c;
          const k = Math.min(1, Math.max(0, (y + 0.1) / 0.2));
          f.col.set(mix([T[0] * 0.75, T[1] * 0.75, T[2] * 0.75], WHITE, k), i * 3);
        }
        return o;
      };
      return f;
    }
    case "text": {
      const tm = textMask(ctx.text || "DRONE SHOW");
      if (tm) {
        const w = Math.min(ctx.halfW * 1.8, 1.6), h = Math.min(0.5, (w * tm.h) / tm.w);
        f.setCloud(maskCloud(tm.data, tm.w, tm.h, n, w, h, () => mix(T, WHITE, 0.6)), rng);
      } else f.bri.fill(0);
      return f;
    }
    case "portrait":
    case "caption":
    case "custom": {
      const src = name === "custom" ? ctx.custom : ctx.portrait;
      if (!src) {
        f.bri.fill(0);
        return f;
      }
      if (name === "caption") {
        const k = src.pos.length / 3, cap = ctx.caption;
        const m = cap ? cap.pos.length / 3 : 0;
        const pos = new Float32Array((k + m) * 3), col = new Float32Array((k + m) * 3), bri = new Float32Array(k + m);
        for (let i = 0; i < k; i++) {
          pos[i * 3] = src.pos[i * 3] * 0.9;
          pos[i * 3 + 1] = src.pos[i * 3 + 1] * 0.9 + 0.07;
          pos[i * 3 + 2] = src.pos[i * 3 + 2] * 0.9;
        }
        col.set(src.col);
        bri.set(src.bri);
        if (cap) {
          pos.set(cap.pos, k * 3);
          col.set(cap.col, k * 3);
          bri.set(cap.bri, k);
        }
        f.setCloud({ pos, col, bri, spacing: src.spacing }, rng);
      } else f.setCloud(src, rng);
      if (name === "custom") f.spin = 0.3;
      return f;
    }
  }
  throw new Error(`unknown formation ${name}`);
}
