/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
/**
 * Browser portrait sampler used by the live preview. Same pipeline as droneshow/portrait.py:
 * subject mask (bridging thin frame lines) -> head-and-shoulders framing -> tone calibrated on
 * the face + local contrast -> feature edges inside the face -> error-diffusion dithering on a
 * hex lattice (drone density follows tone) -> silhouette outline -> colour profile.
 * The final MP4 is always rendered by the Python engine.
 */
import type { Cloud } from "./formations";
import { clamp } from "./core";

export interface PortraitOptions {
  color: string;
  bg: "auto" | "ai" | "keep";
  brightness: number;
  contrast: number;
  detail: number;
  darkCut: number;
  invert: boolean;
}

export interface PortraitResult {
  cloud: Cloud;
  method: string;
  note: string | null;
}

const LONG_SIDE = 420;
const MIN_SPACING = 1.6;

export async function loadBitmap(file: Blob): Promise<ImageBitmap> {
  try {
    return await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    throw new Error("This image could not be decoded. Use JPG, PNG, WEBP or BMP.");
  }
}

function pixels(img: CanvasImageSource & { width: number; height: number }) {
  const sc = Math.min(1, LONG_SIDE / Math.max(img.width, img.height));
  const w = Math.max(16, Math.round(img.width * sc)), h = Math.max(16, Math.round(img.height * sc));
  const cv = document.createElement("canvas");
  cv.width = w;
  cv.height = h;
  const g = cv.getContext("2d", { willReadFrequently: true })!;
  g.drawImage(img, 0, 0, w, h);
  return { data: g.getImageData(0, 0, w, h).data, w, h };
}

// ------------------------------------------------------------------ small image ops
/** Separable max (dilate) or min (erode) over a (2r+1)^2 box on a 0/1 mask. */
function morph(m: Uint8Array, w: number, h: number, r: number, dilate: boolean): Uint8Array {
  const tmp = new Uint8Array(w * h), out = new Uint8Array(w * h);
  const pick = dilate ? (a: number, b: number) => a | b : (a: number, b: number) => a & b;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    let v = dilate ? 0 : 1;
    for (let k = Math.max(0, x - r); k <= Math.min(w - 1, x + r); k++) v = pick(v, m[y * w + k]);
    tmp[y * w + x] = v;
  }
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    let v = dilate ? 0 : 1;
    for (let k = Math.max(0, y - r); k <= Math.min(h - 1, y + r); k++) v = pick(v, tmp[k * w + x]);
    out[y * w + x] = v;
  }
  return out;
}

/** Approximate Gaussian blur: three separable box blurs of radius r. */
function blur(src: Float32Array, w: number, h: number, r: number): Float32Array {
  r = Math.max(1, Math.round(r));
  const a = src.slice(), b = new Float32Array(w * h);
  for (let pass = 0; pass < 3; pass++) {
    for (let y = 0; y < h; y++) {
      let s = 0;
      for (let k = -r; k <= r; k++) s += a[y * w + clamp(k, 0, w - 1)];
      for (let x = 0; x < w; x++) {
        b[y * w + x] = s / (2 * r + 1);
        s += a[y * w + Math.min(w - 1, x + r + 1)] - a[y * w + Math.max(0, x - r)];
      }
    }
    for (let x = 0; x < w; x++) {
      let s = 0;
      for (let k = -r; k <= r; k++) s += b[clamp(k, 0, h - 1) * w + x];
      for (let y = 0; y < h; y++) {
        a[y * w + x] = s / (2 * r + 1);
        s += b[Math.min(h - 1, y + r + 1) * w + x] - b[Math.max(0, y - r) * w + x];
      }
    }
  }
  return a;
}

function percentile(vals: number[], p: number) {
  if (!vals.length) return 0;
  const s = vals.slice().sort((x, y) => x - y);
  return s[clamp(Math.floor((s.length * p) / 100), 0, s.length - 1)];
}

/** Flood the border-coloured background; thin frame lines are bridged so they cannot block it. */
function floodBackground(data: Uint8ClampedArray, w: number, h: number): Uint8Array | null {
  const N = w * h;
  const dist = new Float32Array(N).fill(Infinity);
  const k = Math.max(2, Math.floor(0.04 * Math.min(w, h)));
  for (const d of [0, k]) {
    const ring: number[][] = [];
    for (let x = 0; x < w; x++) ring.push([x, d], [x, h - 1 - d]);
    for (let y = 0; y < h; y++) ring.push([d, y], [w - 1 - d, y]);
    const ref = [0, 1, 2].map((c) => percentile(ring.map(([x, y]) => data[(y * w + x) * 4 + c]), 50));
    const spread = percentile(ring.map(([x, y]) => {
      const i = (y * w + x) * 4;
      return Math.abs(data[i] - ref[0]) + Math.abs(data[i + 1] - ref[1]) + Math.abs(data[i + 2] - ref[2]);
    }), 50);
    const thr = clamp(30 + spread * 1.2, 34, 80);
    for (let i = 0; i < N; i++) {
      const v = (Math.abs(data[i * 4] - ref[0]) + Math.abs(data[i * 4 + 1] - ref[1]) + Math.abs(data[i * 4 + 2] - ref[2])) / thr;
      if (v < dist[i]) dist[i] = v;
    }
  }
  const cand = new Uint8Array(N);
  for (let i = 0; i < N; i++) cand[i] = dist[i] < 1 ? 1 : 0;
  const bridged = morph(cand, w, h, 3, true);
  const flood = new Uint8Array(N), q = new Int32Array(N);
  let qh = 0, qt = 0;
  const push = (i: number) => { if (bridged[i] && !flood[i]) { flood[i] = 1; q[qt++] = i; } };
  for (let x = 0; x < w; x++) { push(x); push((h - 1) * w + x); }
  for (let y = 0; y < h; y++) { push(y * w); push(y * w + w - 1); }
  while (qh < qt) {
    const i = q[qh++], x = i % w;
    if (x > 0) push(i - 1);
    if (x < w - 1) push(i + 1);
    if (i >= w) push(i - w);
    if (i < N - w) push(i + w);
  }
  const non = new Uint8Array(N);
  for (let i = 0; i < N; i++) non[i] = cand[i] ? 0 : 1;
  const thick = morph(non, w, h, 3, false);
  let fg: Uint8Array = new Uint8Array(N);
  for (let i = 0; i < N; i++) {
    const bg = flood[i] && (cand[i] || (dist[i] < 2.2 && !thick[i]));
    fg[i] = bg ? 0 : 1;
  }
  fg = morph(morph(fg, w, h, 3, true), w, h, 3, false);   // close holes
  fg = morph(morph(fg, w, h, 1, false), w, h, 1, true);   // remove specks / thin lines
  // keep the blob nearest the upper centre plus any large blobs
  const label = new Int32Array(N).fill(-1);
  const sizes: number[] = [];
  for (let i = 0; i < N; i++) {
    if (!fg[i] || label[i] >= 0) continue;
    const id = sizes.length;
    let n = 0;
    qh = qt = 0;
    q[qt++] = i;
    label[i] = id;
    while (qh < qt) {
      const j = q[qh++], x = j % w;
      n++;
      for (const nb of [x > 0 ? j - 1 : -1, x < w - 1 ? j + 1 : -1, j - w, j + w]) {
        if (nb >= 0 && nb < N && fg[nb] && label[nb] < 0) { label[nb] = id; q[qt++] = nb; }
      }
    }
    sizes.push(n);
  }
  const total = sizes.reduce((a, b) => a + b, 0);
  if (!total) return null;
  let best = -1, bd = Infinity;
  for (let i = 0; i < N; i++) {
    if (label[i] < 0) continue;
    const d = (i % w - w / 2) ** 2 + (((i / w) | 0) - h * 0.45) ** 2;
    if (d < bd) { bd = d; best = label[i]; }
  }
  const mask = new Uint8Array(N);
  let kept = 0;
  for (let i = 0; i < N; i++) {
    const l = label[i];
    if (l >= 0 && (l === best || sizes[l] > 0.12 * total)) { mask[i] = 1; kept++; }
  }
  const frac = kept / N;
  return frac < 0.06 || frac > 0.97 ? null : mask;
}

/** Heuristic head box (x0, y0, x1, y1): upper-central part of the subject (mirrors estimate_face_region). */
function faceRegion(mask: Uint8Array | null, w: number, h: number): [number, number, number, number] {
  if (mask) {
    let y0 = h, y1 = -1;
    for (let i = 0; i < w * h; i++) if (mask[i]) { const y = (i / w) | 0; if (y < y0) y0 = y; if (y > y1) y1 = y; }
    if (y1 >= 0) {
      const lim = y0 + 0.25 * (y1 - y0);
      let sx = 0, n = 0, mn = w, mx = -1;
      for (let y = y0; y < lim; y++) for (let x = 0; x < w; x++) if (mask[y * w + x]) { sx += x; n++; if (x < mn) mn = x; if (x > mx) mx = x; }
      const cx = n ? sx / n : w / 2;
      const hw = Math.max(n ? (mx - mn) / 2 : w * 0.2, w * 0.08);
      const hh = Math.min(hw * 2.6, (y1 - y0) * 0.6);
      return [cx - hw, y0, cx + hw, y0 + hh];
    }
  }
  return [w * 0.28, h * 0.12, w * 0.72, h * 0.62];
}

function profileColor(p: string, l: number, r: number, g: number, b: number, v: number): [number, number, number] {
  switch (p) {
    case "photo": {
      const m = Math.max(r, g, b, 0.35);
      return [0.7 * (r / m) + 0.3, 0.7 * (g / m) + 0.24, 0.7 * (b / m) + 0.21].map((x) => Math.min(1, x)) as [number, number, number];
    }
    case "white": return [1, 0.97, 0.92];
    case "gold": return [1, 0.78, 0.36];
    case "ice": return [0.66, 0.86, 1];
    case "neon": return [0.78 - 0.48 * v, 0.45 + 0.3 * v, 1];
    case "sunset": return [1, 0.8 - 0.42 * v, 0.4 + 0.22 * v];
    default: return [1, 0.8, 0.7]; // warm
  }
}

/** Serpentine error diffusion on a hex lattice (right 1/2, below-left 1/4, below-right 1/4). */
function diffuse(imp: Float32Array, w: number, h: number, s: number): number[] {
  const dy = s * 0.8660254;
  const nj = Math.floor((h - 1) / dy) + 1, ni = Math.floor((w - 1) / s) + 1;
  const g = new Float32Array(nj * ni);
  for (let j = 0; j < nj; j++) for (let i = 0; i < ni; i++) {
    const x = i * s + (j % 2) * s * 0.5;
    g[j * ni + i] = x < w - 1 ? imp[Math.floor(j * dy) * w + Math.floor(x)] : 0;
  }
  const out: number[] = [];
  for (let j = 0; j < nj; j++) {
    const even = j % 2 === 0, off = even ? -1 : 0, step = even ? 1 : -1;
    for (let c = 0; c < ni; c++) {
      const i = even ? c : ni - 1 - c, p = j * ni + i;
      const v = g[p];
      if (v <= 0) continue;
      let e = v;
      if (v >= 0.5) {
        out.push(i * s + (j % 2) * s * 0.5, j * dy);
        e = v - 1;
      }
      const k = i + step;
      if (k >= 0 && k < ni && g[j * ni + k] > 0) g[j * ni + k] += e * 0.5;
      if (j + 1 < nj) {
        const a = i + off;
        if (a >= 0 && a < ni && g[(j + 1) * ni + a] > 0) g[(j + 1) * ni + a] += e * 0.25;
        if (a + 1 >= 0 && a + 1 < ni && g[(j + 1) * ni + a + 1] > 0) g[(j + 1) * ni + a + 1] += e * 0.25;
      }
    }
  }
  return out;
}

export function portraitCloud(img: CanvasImageSource & { width: number; height: number }, target: number,
  o: PortraitOptions, area: [number, number] = [0.9, 1.18], centerY = 0.03): PortraitResult {
  const full = pixels(img);
  const W0 = full.w, H0 = full.h;
  // ---- subject mask
  let mask0: Uint8Array | null = null;
  let method = "keep", note: string | null = null;
  let hasAlpha = false;
  for (let i = 0; i < W0 * H0; i++) if (full.data[i * 4 + 3] < 250) { hasAlpha = true; break; }
  if (hasAlpha) {
    mask0 = new Uint8Array(W0 * H0);
    for (let i = 0; i < W0 * H0; i++) mask0[i] = full.data[i * 4 + 3] > 127 ? 1 : 0;
    method = "alpha";
  } else if (o.bg !== "keep") {
    mask0 = floodBackground(full.data, W0, H0);
    if (mask0) method = "flood";
    else note = "Background could not be separated; the full photo is used.";
    if (o.bg === "ai") note = (note ? note + " " : "") + "AI removal runs on the render server; the preview uses the fast mask.";
  }
  const hadMask = !!mask0;
  if (!mask0) {
    mask0 = new Uint8Array(W0 * H0);
    for (let y = 0; y < H0; y++) for (let x = 0; x < W0; x++) {
      mask0[y * W0 + x] = ((x - W0 / 2) / (W0 / 2)) ** 2 + ((y - H0 / 2) / (H0 / 2)) ** 2 <= 1 ? 1 : 0;
    }
  }
  // ---- head-and-shoulders framing
  const fb0 = faceRegion(hadMask ? mask0 : null, W0, H0);
  let box: [number, number, number, number] | null = null;
  {
    const fw = Math.max(fb0[2] - fb0[0], 4), fh = Math.max(fb0[3] - fb0[1], 4), cx = (fb0[0] + fb0[2]) / 2;
    const cw = Math.min(W0, 2.4 * fw), y0 = Math.max(0, fb0[1] - 0.18 * fh);
    const ch = Math.min(cw / (area[0] / area[1]), fb0[3] - y0 + fh);
    const x0 = Math.max(0, Math.min(cx - cw / 2, W0 - cw));
    const b: [number, number, number, number] = [Math.floor(x0), Math.floor(y0), Math.floor(Math.min(W0, x0 + cw)), Math.floor(Math.min(H0, y0 + ch))];
    let inBox = 0, all = 0;
    for (let y = 0; y < H0; y++) for (let x = 0; x < W0; x++) if (mask0[y * W0 + x]) {
      all++;
      if (x >= b[0] && x < b[2] && y >= b[1] && y < b[3]) inBox++;
    }
    if (b[2] - b[0] >= 16 && b[3] - b[1] >= 16 && inBox >= 0.3 * Math.max(all, 1)) box = b;
  }
  if (!box) box = [0, 0, W0, H0];
  const w = box[2] - box[0], h = box[3] - box[1], N = w * h;
  const data = new Uint8ClampedArray(N * 4), mask = new Uint8Array(N);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const s = (y + box[1]) * W0 + x + box[0], d = y * w + x;
    data.set(full.data.subarray(s * 4, s * 4 + 4), d * 4);
    mask[d] = mask0[s];
  }
  const fx0 = fb0[0] - box[0], fy0 = fb0[1] - box[1], fx1 = fb0[2] - box[0], fy1 = fb0[3] - box[1];
  const fcx = (fx0 + fx1) / 2, fcy = (fy0 + fy1) / 2;
  const rx = Math.max((fx1 - fx0) / 2, 4) * 1.05, ry = Math.max((fy1 - fy0) / 2, 4) * 1.1;
  const faceW = new Float32Array(N);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    faceW[y * w + x] = clamp(1.6 - 1.2 * Math.hypot((x - fcx) / rx, (y - fcy) / ry), 0, 1);
  }
  // ---- tone: stretch calibrated on the face, then local contrast
  const lum = new Float32Array(N);
  const all: number[] = [], face: number[] = [];
  for (let i = 0; i < N; i++) {
    lum[i] = (0.299 * data[i * 4] + 0.587 * data[i * 4 + 1] + 0.114 * data[i * 4 + 2]) / 255;
    if (mask[i] && (i & 1) === 0) {
      all.push(lum[i]);
      if (faceW[i] > 0.5) face.push(lum[i]);
    }
  }
  const lo = percentile(all, 1.5), hi = percentile(face.length > 100 ? face : all, 99);
  const tone = new Float32Array(N);
  for (let i = 0; i < N; i++) {
    let t = clamp((lum[i] - lo) / Math.max(hi - lo, 1e-3), 0, 1);
    if (o.invert) t = 1 - t;
    tone[i] = t;
  }
  const soft = blur(tone, w, h, Math.max(w, h) / 40);
  for (let i = 0; i < N; i++) tone[i] = clamp(tone[i] + 0.9 * o.contrast * (tone[i] - soft[i]), 0, 1);
  // ---- feature edges
  const sharp = blur(tone, w, h, 1);
  const edge = new Float32Array(N);
  const eref: number[] = [];
  for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
    const i = y * w + x, L = (d: number) => sharp[i + d];
    const gx = L(-w + 1) + 2 * L(1) + L(w + 1) - L(-w - 1) - 2 * L(-1) - L(w - 1);
    const gy = L(w - 1) + 2 * L(w) + L(w + 1) - L(-w - 1) - 2 * L(-w) - L(-w + 1);
    edge[i] = Math.hypot(gx, gy);
    if (mask[i] && faceW[i] > 0.3 && (i & 1) === 0) eref.push(edge[i]);
  }
  const e93 = Math.max(percentile(eref, 93), 1e-4);
  // ---- importance (= drone density)
  const imp = new Float32Array(N);
  const impVals: number[] = [];
  for (let i = 0; i < N; i++) {
    if (!mask[i]) continue;
    const base = Math.pow(tone[i], 1.25), e = Math.pow(clamp(edge[i] / e93, 0, 1), 1.3);
    const dw = o.detail * (0.15 + 0.75 * faceW[i]);
    imp[i] = (base * (1 - dw) + Math.max(base, e) * dw) * (0.72 + 0.28 * faceW[i]);
    if ((i & 1) === 0) impVals.push(imp[i]);
  }
  const cut = o.darkCut > 0 ? percentile(impVals, o.darkCut) : -1;
  for (let i = 0; i < N; i++) {
    if (!mask[i]) continue;
    imp[i] = imp[i] < cut ? 0 : Math.max(imp[i], 0.04);
  }
  // ---- silhouette outline
  const border: number[] = [];
  if (hadMask) {
    const inner = morph(mask, w, h, 1, false);
    for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) if (mask[y * w + x] && !inner[y * w + x]) border.push(x, y);
  }
  const outline = (s: number) => {
    if (!border.length || o.detail <= 0) return [] as number[];
    const cell = s * 1.25, seen = new Set<number>(), out: number[] = [];
    for (let i = 0; i < border.length; i += 2) {
      const key = Math.floor(border[i] / cell) * 100003 + Math.floor(border[i + 1] / cell);
      if (!seen.has(key)) { seen.add(key); out.push(border[i], border[i + 1]); }
    }
    return out;
  };
  const expected = (s: number) => {
    let m = 0;
    const dy = s * 0.8660254;
    for (let j = 0; j * dy < h - 1; j++) for (let x = (j % 2) * s * 0.5; x < w - 1; x += s) m += imp[Math.floor(j * dy) * w + Math.floor(x)];
    return m + outline(s).length / 2;
  };
  let a = MIN_SPACING, b = Math.max(w, h);
  if (expected(a) <= target) b = a;
  else for (let it = 0; it < 22; it++) {
    const m = (a + b) / 2;
    if (expected(m) > target) a = m;
    else b = m;
  }
  let pts = diffuse(imp, w, h, b);
  const ol = outline(b);
  if (ol.length) {
    const cell = b * 0.7, occ = new Set<number>();
    for (let i = 0; i < ol.length; i += 2) occ.add(Math.floor(ol[i] / cell) * 100003 + Math.floor(ol[i + 1] / cell));
    const kept: number[] = [];
    for (let i = 0; i < pts.length; i += 2) {
      if (!occ.has(Math.floor(pts[i] / cell) * 100003 + Math.floor(pts[i + 1] / cell))) kept.push(pts[i], pts[i + 1]);
    }
    pts = kept;
  }
  const nLattice = pts.length / 2;
  pts = pts.concat(ol);
  let k = pts.length / 2;
  let order = Array.from({ length: k }, (_, i) => i);
  if (k > target) { // estimate granularity safety: drop evenly spread points
    const step = k / target;
    order = Array.from({ length: target }, (_, i) => Math.floor(i * step));
    k = target;
  }
  // ---- fit to formation area + relief
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const i of order) {
    x0 = Math.min(x0, pts[i * 2]); x1 = Math.max(x1, pts[i * 2]);
    y0 = Math.min(y0, pts[i * 2 + 1]); y1 = Math.max(y1, pts[i * 2 + 1]);
  }
  const sc = Math.min(area[1] / h, area[0] / w);
  const cxw = (x0 + x1) / 2, cyw = (y0 + y1) / 2;
  const hx = Math.max((x1 - x0) * sc / 2, 1e-3), hy = Math.max((y1 - y0) * sc / 2, 1e-3);
  const pos = new Float32Array(k * 3), col = new Float32Array(k * 3), bri = new Float32Array(k);
  order.forEach((src, i) => {
    const X = pts[src * 2], Y = pts[src * 2 + 1];
    const p = clamp(Math.floor(Y), 0, h - 1) * w + clamp(Math.floor(X), 0, w - 1);
    const tv = src >= nLattice ? 0.6 : clamp(Math.max(tone[p], imp[p]), 0, 1);
    const x = (X - cxw) * sc, y = -(Y - cyw) * sc;
    pos[i * 3] = x;
    pos[i * 3 + 1] = y + centerY;
    pos[i * 3 + 2] = -(0.11 * Math.sqrt(clamp(1 - 0.55 * (x / hx) ** 2 - 0.35 * (y / hy) ** 2, 0, 1)) + 0.035 * tv);
    const v = clamp((Y - y0) / Math.max(y1 - y0, 1), 0, 1);
    col.set(profileColor(o.color, tv, data[p * 4] / 255, data[p * 4 + 1] / 255, data[p * 4 + 2] / 255, v), i * 3);
    bri[i] = clamp((0.22 + 0.78 * Math.pow(tv, 1.1)) * o.brightness, 0, 1.6);
  });
  return { cloud: { pos, col, bri, spacing: b * sc }, method, note };
}
