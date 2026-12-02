/*
 * Drone Show
 * Copyright (c) 2026 Sameer Ahmad Ansari.
 * Developed by Sameer Ahmad.
 * GitHub: https://github.com/sameerahmad005
 * All rights reserved.
 */
/** Custom formation files for the preview — same formats the Python engine accepts. */
import { hexToRgb } from "./core";
import { Cloud, maskCloud } from "./formations";
import { loadBitmap } from "./photo";

function normalise(pts: number[][], cols: number[][] | null, theme: string): Cloud {
  if (!pts.length) throw new Error("Custom formation must contain at least one point with x,y[,z]");
  const P = pts.map((p) => [p[0], p[1], p[2] ?? 0]);
  if (!P.every((p) => p.every(Number.isFinite))) throw new Error("Custom formation contains non-numeric coordinates");
  const mn = [0, 1, 2].map((c) => Math.min(...P.map((p) => p[c])));
  const mx = [0, 1, 2].map((c) => Math.max(...P.map((p) => p[c])));
  const ext = Math.max(mx[0] - mn[0], mx[1] - mn[1], 1e-6);
  const k = P.length;
  const pos = new Float32Array(k * 3), col = new Float32Array(k * 3), bri = new Float32Array(k).fill(0.75);
  const scale255 = cols && cols.some((c) => c.some((v) => v > 1)) ? 255 : 1;
  const th = hexToRgb(theme);
  P.forEach((p, i) => {
    for (let c = 0; c < 3; c++) pos[i * 3 + c] = ((p[c] - (mn[c] + mx[c]) / 2) * 0.85) / ext + (c === 1 ? 0.03 : 0);
    const cc = cols && cols.length === k ? cols[i].map((v) => Math.min(1, Math.max(0, v / scale255))) : th;
    col.set(cc.slice(0, 3), i * 3);
  });
  return { pos, col, bri, spacing: 0.01 };
}

export async function loadCustomFormation(file: File, target: number, theme: string): Promise<Cloud> {
  const ext = file.name.toLowerCase().split(".").pop();
  if (ext === "json") {
    let data: { points?: number[][]; colors?: number[][] };
    try {
      data = JSON.parse(await file.text());
    } catch {
      throw new Error("Custom formation JSON could not be parsed.");
    }
    if (!Array.isArray(data.points)) throw new Error('Custom JSON needs a "points" array of [x, y, z].');
    return normalise(data.points, Array.isArray(data.colors) ? data.colors : null, theme);
  }
  if (ext === "csv") {
    const rows = (await file.text()).split(/\r?\n/)
      .filter((l) => l.trim() && !l.trim().startsWith("#"))
      .map((l) => l.split(",").map((v) => parseFloat(v)))
      .filter((r) => r.length >= 3 && r.every(Number.isFinite));
    return normalise(rows.map((r) => r.slice(0, 3)), rows.every((r) => r.length >= 6) ? rows.map((r) => r.slice(3, 6)) : null, theme);
  }
  const bm = await loadBitmap(file);
  const s = 220, cv = document.createElement("canvas");
  cv.width = cv.height = s;
  const g = cv.getContext("2d", { willReadFrequently: true })!;
  const sc = Math.min(s / bm.width, s / bm.height);
  g.drawImage(bm, (s - bm.width * sc) / 2, (s - bm.height * sc) / 2, bm.width * sc, bm.height * sc);
  const d = g.getImageData(0, 0, s, s).data;
  let transparent = false;
  for (let i = 3; i < d.length; i += 4) if (d[i] < 200) { transparent = true; break; }
  if (!transparent) {
    // opaque image: silhouette = pixels brighter than the mean
    let mean = 0;
    for (let i = 0; i < d.length; i += 4) mean += d[i] + d[i + 1] + d[i + 2];
    mean /= d.length * 0.75;
    for (let i = 0; i < d.length; i += 4) d[i + 3] = d[i] + d[i + 1] + d[i + 2] > mean ? 255 : 0;
  }
  const th = hexToRgb(theme);
  return maskCloud(d, s, s, target, 0.85, 0.85, () => th);
}
