/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
/**
 * Real-time Canvas2D preview of a show: same timeline, formations, matched transitions,
 * fireworks and camera moves as the Python engine, at reduced resolution and drone count.
 */
import { clamp, defaultTimeline, gauss, hexToRgb, match, mulberry32, phaseAt, sstep, Timeline, windowAmount, Phase } from "./core";
import { Cloud, Formation, makeFormation, maskCloud, textMask } from "./formations";

export const BASE_DIST = 2.3;
export const PREVIEW_MAX_DRONES = 4000;

export interface PreviewInput {
  drones: number;
  theme: string;
  text: string;
  formations: string[];
  duration: number | null;
  fireworks: boolean;
  portrait: Cloud | null;
  caption: Cloud | null;
  logo: ImageBitmap | null;
  custom: Cloud | null;
  width: number;
  height: number;
  seed?: number;
  /** How the show ends: fade to black (default) or drones scatter off-screen in every direction. */
  outro?: "fade" | "scatter";
  /** "led": steady round LED dots with a soft glow and no trails/sparkle flashes, like real show drones. */
  look?: "classic" | "led";
}

/** Seconds at the end of a "scatter" outro during which the drones fly away. */
export const SCATTER_SECONDS = 2.6;

const h01 = (i: number, s: number) => {
  const x = Math.sin(i * 12.9898 + s * 78.233) * 43758.5453;
  return x - Math.floor(x);
};

// -------------------------------------------------------------------- fireworks
const FW_STYLES = ["peony", "chrysanthemum", "ring", "willow", "palm", "comet", "strobe", "heart", "crackle"] as const;
interface Shell {
  t0: number; x0: number; apex: number; z: number; rise: number; style: string; life: number;
  drag: number; grav: number; rgb: [number, number, number]; vel: Float32Array; m: number;
}

function hsv(h: number, s: number, v: number): [number, number, number] {
  const f = (n: number) => {
    const k = (n + h * 6) % 6;
    return v - v * s * Math.max(0, Math.min(k, 4 - k, 1));
  };
  return [f(5), f(3), f(1)];
}

function makeShells(tl: Timeline, rng: () => number, halfW: number, halfH: number): Shell[] {
  const shells: Shell[] = [];
  for (const w of tl.fireworks) {
    const count = Math.max(2, Math.round((w.end - w.start) * 1.7));
    for (let s = 0; s < count; s++) {
      const style = FW_STYLES[Math.floor(rng() * FW_STYLES.length)];
      const m = style === "comet" ? 14 : style === "palm" ? 56 : 90 + Math.floor(rng() * 50);
      const vel = new Float32Array(m * 3);
      const sp = 0.55 * (0.7 + 0.5 * rng());
      const tiltA = rng() * Math.PI;
      for (let i = 0; i < m; i++) {
        let x: number, y: number, z: number;
        if (style === "ring") {
          const a = (i / m) * Math.PI * 2;
          x = Math.cos(a); y = Math.sin(a) * Math.cos(tiltA); z = Math.sin(a) * Math.sin(tiltA);
        } else if (style === "heart") {
          const a = (i / m) * Math.PI * 2;
          x = (16 * Math.pow(Math.sin(a), 3)) / 17;
          y = (13 * Math.cos(a) - 5 * Math.cos(2 * a) - 2 * Math.cos(3 * a) - Math.cos(4 * a)) / 17;
          z = 0;
        } else if (style === "palm") {
          const arm = i % 7, a = (arm / 7) * Math.PI * 2, f = 0.55 + 0.45 * ((i / 7) | 0) / (m / 7);
          x = Math.cos(a) * f; y = 0.5 * f + Math.sin(a) * 0.3 * f; z = Math.sin(a) * f * 0.5;
        } else {
          x = gauss(rng); y = gauss(rng); z = gauss(rng);
          const n = Math.hypot(x, y, z) || 1;
          const r = style === "chrysanthemum" ? 1 : 0.8 + 0.2 * rng();
          x = (x / n) * r; y = (y / n) * r; z = (z / n) * r;
        }
        vel[i * 3] = x * sp; vel[i * 3 + 1] = y * sp; vel[i * 3 + 2] = z * sp;
      }
      const gold = style === "willow" || style === "crackle";
      shells.push({
        t0: w.start + rng() * Math.max(0.1, w.end - w.start - 1.4),
        x0: (rng() * 2 - 1) * Math.min(halfW * 0.85, 1),
        apex: 0.2 + rng() * Math.max(0.2, halfH * 0.75),
        z: -0.5 - rng() * 0.6,
        rise: 0.9 + rng() * 0.4,
        style, m, vel,
        life: style === "willow" ? 3 : style === "comet" ? 1.6 : 2.1 + rng() * 0.5,
        drag: style === "willow" ? 1.8 : 2.6,
        grav: style === "willow" ? 0.3 : 0.2,
        rgb: gold ? [1, 0.75, 0.38] : hsv(rng(), 0.55 + 0.4 * rng(), 1),
      });
    }
  }
  return shells.sort((a, b) => a.t0 - b.t0);
}

// -------------------------------------------------------------------- preview
export class Preview {
  readonly W: number;
  readonly H: number;
  readonly U: number;
  readonly n: number;
  readonly tl: Timeline;
  private forms: Formation[] = [];
  private delays: Float32Array[] = [];
  private shells: Shell[];
  private buf: Float32Array;
  private img: ImageData;
  private light: HTMLCanvasElement;
  private lg: CanvasRenderingContext2D;
  private blur1: HTMLCanvasElement;
  private blur2: HTMLCanvasElement;
  private sky: HTMLCanvasElement;
  private skyline: HTMLCanvasElement;
  private stars: Float32Array;
  private lastT = -1;
  private P: Float32Array;
  private C: Float32Array;
  private B: Float32Array;
  private scatter: boolean;
  private led: boolean;

  constructor(private out: HTMLCanvasElement, inp: PreviewInput) {
    this.W = out.width = inp.width;
    this.H = out.height = inp.height;
    this.U = Math.min(this.W, (this.H * 9) / 16);
    const n = (this.n = Math.max(0, Math.min(PREVIEW_MAX_DRONES, Math.round(inp.drones))));
    const seed = inp.seed ?? 7;
    this.scatter = inp.outro === "scatter";
    this.led = inp.look === "led";
    const rng = mulberry32(seed);
    const halfW = this.W / (2 * this.U), halfH = this.H / (2 * this.U);
    const caption = !!inp.text.trim();
    const extras = inp.formations.filter((f) => f !== "custom" || inp.custom);
    this.tl = defaultTimeline(extras, caption, inp.duration, inp.fireworks);
    const theme = hexToRgb(inp.theme);
    const ctx = {
      n, rng, halfW, halfH, theme, portrait: inp.portrait, caption: inp.caption, text: inp.text,
      logo: inp.logo, custom: inp.custom,
    };
    let prev: Formation | null = null;
    // dense portraits on a small canvas would clip to white: dim drones packed closer than ~3 px
    const portraitGain = inp.portrait ? clamp(Math.pow((inp.portrait.spacing * this.U) / 3.2, 1.3), 0.4, 1) : 1;
    this.tl.segments.forEach((s, k) => {
      const reuse = prev && prev.name === s.formation;
      const f = reuse && prev ? prev : makeFormation(s.formation, ctx);
      if (!reuse && (s.formation === "portrait" || s.formation === "caption")) {
        for (let i = 0; i < n; i++) f.bri[i] *= portraitGain;
      }
      if (k > 0 && f !== prev && prev) {
        const A = prev.positions(s.start).slice();
        const Bp = f.positions(s.start + s.transition).slice();
        f.permute(match(A, Bp, n));
      }
      this.forms.push(f);
      const B = f.positions(s.start + s.transition);
      const d = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        const r = h01(i, k);
        const x = B[i * 3], y = B[i * 3 + 1];
        d[i] = s.style === "cascade" ? 0.45 * clamp((0.6 - y) / 1.2, 0, 1) + 0.05 * r
          : s.style === "burst" ? 0.3 * clamp(Math.hypot(x, y) / 0.6, 0, 1) + 0.05 * r
            : s.style === "launch" ? 0.35 * r : s.style === "swirl" ? 0.25 * r : 0.12 * r;
      }
      this.delays.push(d);
      prev = f;
    });
    this.shells = inp.fireworks ? makeShells(this.tl, rng, halfW, halfH) : [];
    this.P = new Float32Array(n * 3);
    this.C = new Float32Array(n * 3);
    this.B = new Float32Array(n);
    // ---- buffers / layers
    this.buf = new Float32Array(this.W * this.H * 3);
    this.light = document.createElement("canvas");
    this.light.width = this.W;
    this.light.height = this.H;
    this.lg = this.light.getContext("2d")!;
    this.img = this.lg.createImageData(this.W, this.H);
    this.blur1 = document.createElement("canvas");
    this.blur1.width = Math.max(1, this.W >> 2);
    this.blur1.height = Math.max(1, this.H >> 2);
    this.blur2 = document.createElement("canvas");
    this.blur2.width = Math.max(1, (this.W / 14) | 0);
    this.blur2.height = Math.max(1, (this.H / 14) | 0);
    this.sky = this.makeSky();
    this.skyline = this.makeSkyline(rng);
    const ns = Math.round((this.W * this.H) / 900);
    this.stars = new Float32Array(ns * 4);
    for (let i = 0; i < ns; i++) {
      this.stars.set([rng() * this.W * 1.2 - this.W * 0.1, rng() * this.H * 0.8, 0.2 + 0.8 * Math.pow(rng(), 3), rng() * 6.28], i * 4);
    }
  }

  phase(t: number): Phase {
    return phaseAt(this.tl, t);
  }

  get duration() {
    return this.tl.duration;
  }

  private makeSky() {
    const c = document.createElement("canvas");
    c.width = this.W;
    c.height = this.H;
    const g = c.getContext("2d")!;
    const gr = g.createLinearGradient(0, 0, 0, this.H);
    gr.addColorStop(0, "#02030a");
    gr.addColorStop(0.55, "#070c22");
    gr.addColorStop(0.85, "#16163a");
    gr.addColorStop(1, "#2a1d3c");
    g.fillStyle = gr;
    g.fillRect(0, 0, this.W, this.H);
    const glow = g.createRadialGradient(this.W / 2, this.H * 1.05, 10, this.W / 2, this.H * 1.05, this.H * 0.45);
    glow.addColorStop(0, "rgba(255,150,90,0.22)");
    glow.addColorStop(1, "rgba(255,150,90,0)");
    g.fillStyle = glow;
    g.fillRect(0, 0, this.W, this.H);
    const mw = g.createLinearGradient(0, this.H * 0.1, this.W, this.H * 0.5);
    mw.addColorStop(0, "rgba(120,130,200,0)");
    mw.addColorStop(0.5, "rgba(140,150,220,0.06)");
    mw.addColorStop(1, "rgba(120,130,200,0)");
    g.fillStyle = mw;
    g.fillRect(0, 0, this.W, this.H);
    return c;
  }

  private makeSkyline(rng: () => number) {
    const c = document.createElement("canvas");
    c.width = Math.round(this.W * 1.2);
    c.height = this.H;
    const g = c.getContext("2d")!;
    const base = this.H * 0.93;
    for (const [layer, col, hmax] of [[0, "#0a0c1c", 0.13], [1, "#04050c", 0.09]] as const) {
      let x = 0;
      while (x < c.width) {
        const bw = (0.025 + rng() * 0.05) * this.W, bh = (0.02 + rng() * hmax) * this.H;
        g.fillStyle = col;
        g.fillRect(x, base - bh + layer * this.H * 0.02, bw, this.H);
        if (layer === 1) {
          g.fillStyle = "rgba(255,200,120,0.55)";
          for (let wy = base - bh + 6; wy < this.H - 4; wy += 5) {
            for (let wx = x + 2; wx < x + bw - 2; wx += 4) if (rng() < 0.12) g.fillRect(wx, wy, 1.2, 1.4);
          }
        }
        x += bw + rng() * 3;
      }
    }
    g.fillStyle = "#020309";
    g.fillRect(0, base + this.H * 0.04, c.width, this.H);
    return c;
  }

  private camera(t: number) {
    const ks = this.tl.camera;
    let a = ks[0], b = ks[ks.length - 1];
    for (let i = 0; i + 1 < ks.length; i++) if (t >= ks[i].t && t <= ks[i + 1].t) { a = ks[i]; b = ks[i + 1]; break; }
    if (t > ks[ks.length - 1].t) a = b;
    const u = a === b ? 0 : sstep((t - a.t) / Math.max(b.t - a.t, 1e-6));
    const L = (x: number, y: number) => x + (y - x) * u;
    return {
      yaw: L(a.yaw, b.yaw) + 0.006 * Math.sin(0.7 * t),
      pitch: L(a.pitch, b.pitch) + 0.004 * Math.sin(0.9 * t + 1),
      dist: L(a.dist, b.dist), ty: L(a.ty, b.ty),
    };
  }

  /** Drone positions/colours/brightness at time t (filled into this.P/C/B). */
  private drones(t: number) {
    const { n, tl } = this;
    const ph = phaseAt(tl, t);
    const k = ph.index, s = tl.segments[k], f = this.forms[k];
    const Bp = f.positions(t), Bc = f.colors(), Bb = f.bri;
    const P = this.P, C = this.C, B = this.B;
    if (ph.transitioning && k > 0) {
      const pf = this.forms[k - 1];
      const Ap = pf.positions(t), Ac = pf.colors(), Ab = pf.bri, d = this.delays[k];
      const u = (t - s.start) / s.transition;
      for (let i = 0; i < n; i++) {
        const e = sstep((u - d[i]) / Math.max(1 - d[i], 0.2));
        const ax = Ap[i * 3], ay = Ap[i * 3 + 1], az = Ap[i * 3 + 2];
        const bx = Bp[i * 3], by = Bp[i * 3 + 1], bz = Bp[i * 3 + 2];
        const r = h01(i, k + 0.5);
        let c1x = ax, c1y = ay, c1z = az, c2x = bx, c2y = by, c2z = bz;
        switch (s.style) {
          case "launch": c1y += 0.35 + 0.25 * r; c2y -= 0.12; break;
          case "swirl": c1x -= az * 0.9; c1z += ax * 0.9; c1y += 0.08; c2x += bz * 0.9; c2z -= bx * 0.9; break;
          case "burst": c1x = ax * 1.7 + (r - 0.5) * 0.2; c1y = ay * 1.7; c1z = az * 1.7 + 0.1; c2x = bx * 1.4; c2y = by * 1.4; c2z = bz * 1.4; break;
          case "cascade": c1y += 0.15; c1z += 0.2; c2y += 0.25; break;
          default: c1x = ax + (bx - ax) / 3; c1y = ay + (by - ay) / 3; c1z = az + (bz - az) / 3 + 0.08;
            c2x = ax + (2 * (bx - ax)) / 3; c2y = ay + (2 * (by - ay)) / 3; c2z = az + (2 * (bz - az)) / 3 + 0.08;
        }
        const m = 1 - e, w0 = m * m * m, w1 = 3 * m * m * e, w2 = 3 * m * e * e, w3 = e * e * e;
        P[i * 3] = w0 * ax + w1 * c1x + w2 * c2x + w3 * bx;
        P[i * 3 + 1] = w0 * ay + w1 * c1y + w2 * c2y + w3 * by;
        P[i * 3 + 2] = w0 * az + w1 * c1z + w2 * c2z + w3 * bz;
        for (let c = 0; c < 3; c++) C[i * 3 + c] = Ac[i * 3 + c] + (Bc[i * 3 + c] - Ac[i * 3 + c]) * e;
        const energy = Math.sin(Math.PI * e);
        const bb = Ab[i] + (Bb[i] - Ab[i]) * e;
        B[i] = bb * (1 + 0.25 * energy) + 0.08 * energy * Math.max(Ab[i], Bb[i]);
      }
    } else {
      P.set(Bp);
      C.set(Bc);
      B.set(Bb);
    }
    // scatter outro: every drone breaks away on its own heading and accelerates out of frame
    const t0 = tl.duration - SCATTER_SECONDS;
    if (this.scatter && t > t0) {
      const u = (t - t0) / SCATTER_SECONDS;
      for (let i = 0; i < n; i++) {
        const d = 0.4 * h01(i, 91);
        const e = clamp((u - d) / (1 - d), 0, 1);
        if (e <= 0) continue;
        const x = P[i * 3], y = P[i * 3 + 1];
        const a = Math.atan2(y + 0.05, x) + (h01(i, 92) - 0.5) * 2.2;
        const up = 0.5 + 0.5 * h01(i, 93);
        const dist = (3.5 + 3 * h01(i, 94)) * e * e;
        P[i * 3] += Math.cos(a) * dist;
        P[i * 3 + 1] += (Math.sin(a) * 0.8 + up * 0.5) * dist;
        P[i * 3 + 2] += (h01(i, 95) - 0.5) * 1.5 * dist;
      }
    }
    // twinkle, sparkles, shimmer, sphere pulse
    if (this.led) {
      // real drones hold a steady LED colour; only the sphere breathes with the beat
      const pulse = ph.name === "sphere" ? Math.pow(0.5 + 0.5 * Math.cos((2 * Math.PI * t * tl.bpm) / 60), 6) * 0.12 : 0;
      if (pulse) for (let i = 0; i < n; i++) B[i] *= 1 + pulse;
      return;
    }
    const spark = windowAmount(tl.sparkles, t);
    const shimmer = tl.shimmerAfter !== null && t > tl.shimmerAfter ? Math.min(1, (t - tl.shimmerAfter) / 1.5) : 0;
    const pulse = ph.name === "sphere" ? Math.pow(0.5 + 0.5 * Math.cos((2 * Math.PI * t * tl.bpm) / 60), 6) * 0.25 : 0;
    const slot = Math.floor(t * 12);
    for (let i = 0; i < n; i++) {
      let b = B[i] * (0.9 + 0.1 * Math.sin(6.3 * t + i * 1.7)) * (1 + pulse);
      if (shimmer > 0) b *= 1 + 0.18 * shimmer * Math.sin(3 * t - P[i * 3 + 1] * 9);
      if (spark > 0 && b > 0.01 && h01(i, slot) < 0.012 * spark) {
        b += 1.1;
        C[i * 3] = C[i * 3 + 1] = C[i * 3 + 2] = 1;
      }
      B[i] = b;
    }
  }

  render(t: number) {
    const { W, H, U, n, buf } = this;
    const cam = this.camera(t);
    // trails: decay scaled by elapsed time (0.62 per 1/30 s)
    const dt = this.lastT < 0 || t < this.lastT || t - this.lastT > 0.5 ? 1 : t - this.lastT;
    const decay = dt >= 1 || this.led ? 0 : Math.pow(0.62, dt * 30);
    this.lastT = t;
    for (let i = 0; i < buf.length; i++) buf[i] *= decay;
    const cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw), cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
    const cx0 = W / 2, cy0 = H * 0.47;
    const exposure = clamp(Math.sqrt(2500 / Math.max(n, 1)) * 1.4, 1, 2.4) * (U / 360) ** 0.3;
    const splat = (x: number, y: number, z: number, r: number, g: number, b: number, inten: number) => {
      const X = x * cy + z * sy, Z0 = -x * sy + z * cy, Y0 = y - cam.ty;
      const Y = Y0 * cp - Z0 * sp, Z = Y0 * sp + Z0 * cp;
      const zc = cam.dist - Z;
      if (zc < 0.2) return;
      const k = BASE_DIST / zc;
      const sx = cx0 + X * k * U, syy = cy0 - Y * k * U;
      if (sx < 0 || syy < 0 || sx >= W - 1 || syy >= H - 1) return;
      const ix = sx | 0, iy = syy | 0, fx = sx - ix, fy = syy - iy;
      const v = inten * Math.min(1.6, k);
      const w00 = (1 - fx) * (1 - fy) * v, w10 = fx * (1 - fy) * v, w01 = (1 - fx) * fy * v, w11 = fx * fy * v;
      let o = (iy * W + ix) * 3;
      buf[o] += r * w00; buf[o + 1] += g * w00; buf[o + 2] += b * w00;
      buf[o + 3] += r * w10; buf[o + 4] += g * w10; buf[o + 5] += b * w10;
      o += W * 3;
      buf[o] += r * w01; buf[o + 1] += g * w01; buf[o + 2] += b * w01;
      buf[o + 3] += r * w11; buf[o + 4] += g * w11; buf[o + 5] += b * w11;
    };
    // LED look: a round dot (bright core + soft gaussian halo) whose size follows depth
    const dot = (x: number, y: number, z: number, r: number, g: number, b: number, inten: number) => {
      const X = x * cy + z * sy, Z0 = -x * sy + z * cy, Y0 = y - cam.ty;
      const Y = Y0 * cp - Z0 * sp, Z = Y0 * sp + Z0 * cp;
      const zc = cam.dist - Z;
      if (zc < 0.2) return;
      const k = BASE_DIST / zc;
      const sx = cx0 + X * k * U, syy = cy0 - Y * k * U;
      if (sx < 2 || syy < 2 || sx >= W - 3 || syy >= H - 3) return;
      const sig = clamp(0.55 * k * (U / 360) ** 0.5, 0.45, 1.6), inv = 1 / (2 * sig * sig);
      const v = inten * Math.min(1.4, k);
      const ix = Math.round(sx), iy = Math.round(syy), fx = sx - ix, fy = syy - iy;
      for (let dy = -2; dy <= 2; dy++) {
        const ey = (dy - fy) * (dy - fy);
        let o = ((iy + dy) * W + ix - 2) * 3;
        for (let dx = -2; dx <= 2; dx++, o += 3) {
          const w = Math.exp(-((dx - fx) * (dx - fx) + ey) * inv) * v;
          if (w < 0.5) continue;
          buf[o] += r * w; buf[o + 1] += g * w; buf[o + 2] += b * w;
        }
      }
    };
    if (n > 0) {
      this.drones(t);
      const P = this.P, C = this.C, B = this.B;
      const paint = this.led ? dot : splat, gain = this.led ? 200 : 230;
      for (let i = 0; i < n; i++) {
        if (B[i] <= 0.004) continue;
        paint(P[i * 3], P[i * 3 + 1], P[i * 3 + 2], C[i * 3], C[i * 3 + 1], C[i * 3 + 2], B[i] * gain * exposure);
      }
    }
    // fireworks (analytic drag + gravity, so any t can be sampled directly)
    let flash = 0;
    for (const s of this.shells) {
      const tb = s.t0 + s.rise;
      if (t < s.t0 || t > tb + s.life) continue;
      if (t < tb) {
        const u = (t - s.t0) / s.rise, y = -this.H / (2 * U) + (s.apex + this.H / (2 * U)) * (1 - (1 - u) * (1 - u));
        for (let q = 0; q < 4; q++) splat(s.x0 + (h01(q, t) - 0.5) * 0.004, y - q * 0.012, s.z, 1, 0.8, 0.5, 260 * (1 - q * 0.22));
        continue;
      }
      const tau = t - tb, fade = Math.pow(1 - tau / s.life, 1.5);
      if (tau < 0.15) flash = Math.max(flash, 1 - tau / 0.15);
      const k = s.drag;
      for (let tr = 0; tr < (s.style === "chrysanthemum" || s.style === "willow" ? 4 : 2); tr++) {
        const tt = Math.max(0, tau - tr * 0.035);
        const e = 1 - Math.exp(-k * tt);
        const gy = -s.grav * (tt - e / k) / k;
        for (let i = 0; i < s.m; i++) {
          if (s.style === "strobe" && h01(i, Math.floor(t * 14)) < 0.5) continue;
          let inten = 300 * fade * (1 - tr * 0.3) * (s.style === "comet" ? 2.2 : 1);
          let r = s.rgb[0], g = s.rgb[1], b = s.rgb[2];
          if (s.style === "crackle" && tau > s.life * 0.6) {
            if (h01(i, Math.floor(t * 20)) > 0.4) continue;
            inten *= 1.6; r = g = b = 1;
          }
          splat(s.x0 + (s.vel[i * 3] * e) / k, s.apex + (s.vel[i * 3 + 1] * e) / k + gy, s.z + (s.vel[i * 3 + 2] * e) / k, r, g, b, inten);
        }
      }
    }
    // tone map into ImageData
    const px = this.img.data;
    // soft highlight roll-off: overlapping drones compress instead of clipping to flat white
    const knee = (v: number) => (v < 150 ? v : 150 + 105 * (1 - Math.exp((150 - v) / 105)));
    for (let i = 0, j = 0; i < buf.length; i += 3, j += 4) {
      px[j] = knee(buf[i]); px[j + 1] = knee(buf[i + 1]); px[j + 2] = knee(buf[i + 2]); px[j + 3] = 255;
    }
    this.lg.putImageData(this.img, 0, 0);
    // compose: sky -> stars -> lights -> skyline -> bloom
    const g = this.out.getContext("2d")!;
    g.globalCompositeOperation = "source-over";
    g.globalAlpha = 1;
    g.drawImage(this.sky, 0, 0);
    if (flash > 0) {
      g.fillStyle = `rgba(120,110,160,${0.12 * flash})`;
      g.fillRect(0, 0, W, H);
    }
    g.fillStyle = "#fff";
    const st = this.stars, shift = -cam.yaw * W * 0.4;
    for (let i = 0; i < st.length; i += 4) {
      g.globalAlpha = st[i + 2] * (0.7 + 0.3 * Math.sin(2 * t + st[i + 3]));
      g.fillRect(st[i] + shift, st[i + 1], 1, 1);
    }
    g.globalAlpha = 1;
    g.globalCompositeOperation = "lighter";
    g.drawImage(this.light, 0, 0);
    g.globalCompositeOperation = "source-over";
    g.drawImage(this.skyline, -this.W * 0.1 - cam.yaw * W * 0.8, 0);
    const b1 = this.blur1.getContext("2d")!, b2 = this.blur2.getContext("2d")!;
    b1.imageSmoothingQuality = b2.imageSmoothingQuality = "high";
    b1.drawImage(this.light, 0, 0, this.blur1.width, this.blur1.height);
    b2.drawImage(this.blur1, 0, 0, this.blur2.width, this.blur2.height);
    g.globalCompositeOperation = "lighter";
    g.imageSmoothingQuality = "high";
    g.globalAlpha = 0.45;
    g.drawImage(this.blur1, 0, 0, W, H);
    g.globalAlpha = 0.7;
    g.drawImage(this.blur2, 0, 0, W, H);
    g.globalCompositeOperation = "source-over";
    // fade in / out
    // (a scatter outro ends on the empty sky the intro starts from, so it loops without a black frame)
    const fade = this.scatter ? 1 : Math.min(sstep(t / 0.8), sstep((this.tl.duration - t) / 1.2));
    if (fade < 1) {
      g.globalAlpha = 1 - fade;
      g.fillStyle = "#000";
      g.fillRect(0, 0, W, H);
      g.globalAlpha = 1;
    }
  }
}

/** Caption cloud placed under the portrait (mirrors droneshow.formations.caption_points). */
export function captionCloud(text: string, target: number, theme: string, halfW: number): Cloud | null {
  const tm = textMask(text);
  if (!tm || target <= 0) return null;
  const w = Math.min(halfW * 1.7, 0.95), h = Math.min(0.13, (w * tm.h) / tm.w);
  const t = hexToRgb(theme);
  return maskCloud(tm.data, tm.w, tm.h, target, w, h, () => [0.5 + 0.5 * t[0], 0.5 + 0.5 * t[1], 0.5 + 0.5 * t[2]], -0.6);
}

/** Preview canvas size for an output resolution (long side capped for speed). */
export function previewSize(res: string, longSide = 640): [number, number] {
  const [w, h] = res.split("x").map(Number);
  const s = longSide / Math.max(w, h);
  return [Math.round(w * s), Math.round(h * s)];
}
