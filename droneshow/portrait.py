# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Photo -> drone positions.

Pipeline: subject mask -> head-and-shoulders framing around the face -> tone mapping
calibrated on the face, with local contrast -> feature edges (eyes, brows, nose, lips,
glasses, hairline) drawn inside the face -> error-diffusion dithering on a hexagonal
lattice, so drone *density* follows the photo's tones -> crisp silhouette outline ->
fit to the formation area with gentle 3-D relief.

Accuracy guard: the lattice spacing never drops below ``MIN_SPACING_PX`` working-image
pixels, so asking for more drones than the photo has detail yields *fewer* portrait
drones (the rest stay dark) instead of a mushy, over-dense face.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Tuple

import numpy as np
from PIL import Image, ImageFilter

from .mathutil import hex_lattice
from .photo import (PreprocessOptions, SubjectMask, detect_face, estimate_face_region, preprocess,
                    subject_mask)

WARM = np.array([1.0, 0.80, 0.70], np.float32)
MIN_SPACING_PX = 1.6


@dataclass
class PortraitOptions:
    color: str = "warm"
    bg: str = "auto"
    dark_cut: float = 16.0
    invert: bool = False
    brightness: float = 1.0
    contrast: float = 1.0
    detail: float = 0.5
    rotate: int = 0


@dataclass
class PointSet:
    pos: np.ndarray                 # (K,3) world units
    col: np.ndarray                 # (K,3) 0..1
    bri: np.ndarray                 # (K,)
    spacing: float                  # world units between neighbours
    meta: dict = field(default_factory=dict)

    def __len__(self):
        return len(self.pos)


def _sobel(a: np.ndarray) -> np.ndarray:
    p = np.pad(a, 1, mode="edge")
    gx = (p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[1:-1, :-2] + p[2:, :-2])
    gy = (p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:])
    return np.hypot(gx, gy)


def _colorize(profile: str, rgb_samples: np.ndarray, y_norm: np.ndarray) -> np.ndarray:
    n = len(rgb_samples)
    if profile == "photo":
        c = rgb_samples / np.maximum(rgb_samples.max(1, keepdims=True), 0.35)
        return (0.7 * c + 0.3 * WARM).astype(np.float32)
    if profile == "white":
        return np.tile(np.array([1.0, 0.97, 0.92], np.float32), (n, 1))
    if profile == "gold":
        return np.tile(np.array([1.0, 0.78, 0.36], np.float32), (n, 1))
    if profile == "ice":
        return np.tile(np.array([0.66, 0.86, 1.0], np.float32), (n, 1))
    if profile == "neon":  # violet (top) -> electric blue (bottom)
        a, b = np.array([0.78, 0.45, 1.0]), np.array([0.3, 0.75, 1.0])
        return (a + (b - a) * y_norm[:, None]).astype(np.float32)
    if profile == "sunset":  # gold (top) -> magenta (bottom)
        a, b = np.array([1.0, 0.8, 0.4]), np.array([1.0, 0.38, 0.62])
        return (a + (b - a) * y_norm[:, None]).astype(np.float32)
    return np.tile(WARM, (n, 1))


def _diffuse(w: int, h: int, s: float, imp: np.ndarray):
    """Error-diffusion dither of ``imp`` (0..1) onto a hexagonal lattice with spacing ``s``.

    Serpentine Floyd-Steinberg adapted to the hex neighbourhood (right, below-left,
    below-right). Drone density follows tone, so dark clothing and hair stay sparse and the
    eyes, brows and mouth read as shapes instead of being filled in. Error never flows into
    empty (background) cells. Returns the kept X, Y lattice coordinates.
    """
    s = max(float(s), 1e-3)
    dy = s * 0.8660254
    nj, ni = int((h - 1) / dy) + 1, int((w - 1) / s) + 1
    jj, ii = np.mgrid[0:nj, 0:ni]
    X = ii * s + (jj % 2) * s * 0.5
    Y = jj * dy
    inside = X < w - 1
    vals = np.where(inside, imp[Y.astype(int), np.minimum(X, w - 1).astype(int)], 0.0)
    grid = vals.astype(np.float64).tolist()
    keep = np.zeros((nj, ni), bool)
    for j in range(nj):
        row = grid[j]
        nxt = grid[j + 1] if j + 1 < nj else None
        off = -1 if j % 2 == 0 else 0           # cells below: even rows (i-1, i), odd rows (i, i+1)
        if j % 2 == 0:
            order, step = range(ni), 1
        else:
            order, step = range(ni - 1, -1, -1), -1
        kept = []
        for i in order:
            v = row[i]
            if v <= 0.0:
                continue
            if v >= 0.5:
                kept.append(i)
                e = v - 1.0
            else:
                e = v
            k = i + step
            if 0 <= k < ni and row[k] > 0.0:
                row[k] += e * 0.5
            if nxt is not None:
                a = i + off
                if 0 <= a < ni and nxt[a] > 0.0:
                    nxt[a] += e * 0.25
                if 0 <= a + 1 < ni and nxt[a + 1] > 0.0:
                    nxt[a + 1] += e * 0.25
        if kept:
            keep[j, kept] = True
    keep &= inside
    return X[keep].astype(np.float32), Y[keep].astype(np.float32)


def _lattice_mass(w: int, h: int, s: float, imp: np.ndarray) -> float:
    """Expected number of drones the dither keeps at spacing ``s`` (error diffusion preserves mean)."""
    X, Y, _, _ = hex_lattice(w, h, s)
    return float(imp[Y.astype(int), X.astype(int)].sum())


def _frame(mask: np.ndarray, face, w: int, h: int, area_aspect: float):
    """Head-and-shoulders crop box, so the face gets most of the formation rather than the torso."""
    fx0, fy0, fx1, fy1 = face
    fw, fh = max(fx1 - fx0, 4), max(fy1 - fy0, 4)
    cx = (fx0 + fx1) / 2
    cw = min(float(w), 2.4 * fw)
    y0 = max(0.0, fy0 - 0.18 * fh)
    ch = min(cw / area_aspect, (fy1 - y0) + 1.0 * fh)
    y1 = min(float(h), y0 + ch)
    x0 = max(0.0, min(cx - cw / 2, w - cw))
    box = (int(x0), int(y0), int(min(w, x0 + cw)), int(y1))
    if box[2] - box[0] < 16 or box[3] - box[1] < 16:
        return None
    # never crop away most of the subject (full-body shots, pets and objects keep their framing)
    kept = mask[box[1]:box[3], box[0]:box[2]].sum()
    return box if kept >= 0.3 * max(mask.sum(), 1) else None


def build_portrait(image: Image.Image, target_n: int, opts: PortraitOptions,
                   area: Tuple[float, float] = (0.9, 1.18), rng: Optional[np.random.Generator] = None,
                   center_y: float = 0.03) -> PointSet:
    """Convert a photo into at most ``target_n`` drone positions fitted inside ``area`` (w, h)."""
    rng = rng or np.random.default_rng(0)
    if target_n <= 0:
        return PointSet(np.zeros((0, 3), np.float32), np.zeros((0, 3), np.float32), np.zeros(0, np.float32),
                        0.02, {"method": "none", "count": 0})
    im = preprocess(image, PreprocessOptions(rotate=opts.rotate))
    sm: SubjectMask = subject_mask(im, opts.bg)
    rgb_im = im.convert("RGB")
    W0, H0 = rgb_im.size
    if sm.mask is not None:
        mask0 = np.asarray(sm.mask) > 127
    else:  # soft oval so the photo rectangle never shows
        yy, xx = np.mgrid[0:H0, 0:W0]
        mask0 = (((xx - W0 / 2) / (W0 / 2)) ** 2 + ((yy - H0 / 2) / (H0 / 2)) ** 2) <= 1.0
    if not mask0.any():
        mask0 = np.ones((H0, W0), bool)

    # ---- framing: head and shoulders around the detected (or estimated) face ----------------
    face = detect_face(rgb_im)
    face_box0 = face or estimate_face_region(mask0 if sm.mask is not None else None, W0, H0)
    box = _frame(mask0, face_box0, W0, H0, area[0] / area[1])
    if box is None:
        ys, xs = np.nonzero(mask0)
        pad = int(0.03 * max(W0, H0))
        box = (max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad),
               min(W0, int(xs.max()) + pad + 1), min(H0, int(ys.max()) + pad + 1))
    rgb_im = rgb_im.crop(box)
    mask = mask0[box[1]:box[3], box[0]:box[2]]
    fx0, fy0, fx1, fy1 = (face_box0[0] - box[0], face_box0[1] - box[1],
                          face_box0[2] - box[0], face_box0[3] - box[1])
    w, h = rgb_im.size
    rgb = np.asarray(rgb_im).astype(np.float32) / 255.0
    lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32)

    # ---- tone: robust stretch calibrated on the face + local contrast ----------------------
    cx, cy = (fx0 + fx1) / 2, (fy0 + fy1) / 2
    rx, ry = max((fx1 - fx0) / 2, 4) * 1.05, max((fy1 - fy0) / 2, 4) * 1.1
    yy, xx = np.mgrid[0:h, 0:w]
    face_w = np.clip(1.6 - 1.2 * np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2), 0, 1).astype(np.float32)
    ref = mask & (face_w > 0.5)
    ref = ref if ref.sum() > 200 else mask
    lo = float(np.percentile(lum[mask], 1.5))
    hi = float(np.percentile(lum[ref], 99))
    tone = np.clip((lum - lo) / max(hi - lo, 1e-3), 0, 1)
    if opts.invert:
        tone = 1 - tone
    t8 = Image.fromarray((tone * 255).astype(np.uint8))
    blur = np.asarray(t8.filter(ImageFilter.GaussianBlur(max(w, h) / 40))).astype(np.float32) / 255
    tone = np.clip(tone + 0.9 * opts.contrast * (tone - blur), 0, 1)

    # ---- feature edges: eyes, brows, nose, lips, glasses, hairline -------------------------
    sharp = np.asarray(Image.fromarray((tone * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(max(0.8, max(w, h) / 500)))).astype(np.float32) / 255
    edge = _sobel(sharp)
    fm = mask & (face_w > 0.3)
    e_ref = edge[fm] if fm.sum() > 100 else edge[mask]
    edge = np.clip(edge / max(float(np.percentile(e_ref, 93)), 1e-4), 0, 1) ** 1.3

    # importance = drone density: tone everywhere, feature edges drawn inside the face
    base = tone ** 1.25
    dw = opts.detail * (0.15 + 0.75 * face_w)
    imp = base * (1 - dw) + np.maximum(base, edge) * dw
    imp = imp * (0.72 + 0.28 * face_w)          # spend the budget on the face first
    imp = np.where(mask, imp, 0.0)
    if opts.dark_cut > 0:
        cut = float(np.percentile(imp[mask], opts.dark_cut))
        imp = np.where(imp < cut, 0.0, imp)
    imp = np.where(mask & (imp > 0), np.maximum(imp, 0.04), 0.0).astype(np.float32)

    # ---- silhouette outline (pixels on the mask border) for a crisp shape ------------------
    outline_pts = None
    if sm.mask is not None:
        mi = Image.fromarray((mask * 255).astype(np.uint8))
        inner = np.asarray(mi.filter(ImageFilter.MinFilter(3))) > 127
        border = mask & ~inner
        border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = False
        by, bx = np.nonzero(border)
        if len(bx):
            outline_pts = (bx.astype(np.float32), by.astype(np.float32))

    def outline(s):
        if outline_pts is None or opts.detail <= 0:
            return np.zeros(0, np.float32), np.zeros(0, np.float32)
        bx, by = outline_pts
        cell = s * 1.25
        key = (bx // cell).astype(np.int64) * 100003 + (by // cell).astype(np.int64)
        _, first = np.unique(key, return_index=True)
        return bx[first], by[first]

    def expected(s):
        return _lattice_mass(w, h, s, imp) + len(outline(s)[0])

    s_min = MIN_SPACING_PX
    capped = expected(s_min) <= target_n
    if capped:
        s_img = s_min
    else:
        lo_s, hi_s = s_min, float(max(w, h))
        for _ in range(24):  # bisection on lattice spacing to hit the drone budget
            mid = (lo_s + hi_s) / 2
            if expected(mid) > target_n:
                lo_s = mid
            else:
                hi_s = mid
        s_img = hi_s
    X, Y = _diffuse(w, h, s_img, imp)
    ox, oy = outline(s_img)
    if len(ox):  # drop dithered drones that would sit on top of an outline drone
        cell = s_img * 0.7
        occ = np.unique((ox // cell).astype(np.int64) * 100003 + (oy // cell).astype(np.int64))
        lk = (X // cell).astype(np.int64) * 100003 + (Y // cell).astype(np.int64)
        keep = ~np.isin(lk, occ)
        X, Y = X[keep], Y[keep]
    is_outline = np.concatenate([np.zeros(len(X), bool), np.ones(len(ox), bool)])
    X = np.concatenate([X, ox])
    Y = np.concatenate([Y, oy])
    if len(X) > target_n:  # estimate granularity safety
        keep = np.sort(rng.choice(len(X), target_n, replace=False))
        X, Y, is_outline = X[keep], Y[keep], is_outline[keep]
    if len(X) == 0:  # pathological (e.g. blank image): fall back to the mask lattice
        X, Y, _, _ = hex_lattice(w, h, max(s_img, 2.0))
        ok = mask[Y.astype(int), X.astype(int)]
        X, Y = X[ok][:target_n], Y[ok][:target_n]
        is_outline = np.zeros(len(X), bool)
    xi, yi = np.clip(X.astype(int), 0, w - 1), np.clip(Y.astype(int), 0, h - 1)
    tv = np.where(is_outline, 0.6, np.clip(np.maximum(tone[yi, xi], imp[yi, xi]), 0, 1))

    # ---- fit to formation area + relief ----------------------------------------------------
    aw, ah = area
    sc = min(ah / h, aw / w)
    x = (X - w / 2) * sc
    y = -(Y - h / 2) * sc
    shift_x = shift_y = 0.0
    if len(x):
        shift_x, shift_y = float((x.max() + x.min()) / 2), float((y.max() + y.min()) / 2)
        x -= shift_x
        y -= shift_y
    y += center_y
    rxn = x / max(np.abs(x).max() if len(x) else 1, 1e-3)
    ryn = y / max(np.abs(y).max() if len(y) else 1, 1e-3)
    z = -(0.11 * np.sqrt(np.clip(1 - 0.55 * rxn ** 2 - 0.35 * ryn ** 2, 0, 1)) + 0.035 * tv)
    pos = np.stack([x, y, z], 1).astype(np.float32)

    ynorm = (Y - Y.min()) / max(np.ptp(Y), 1e-6) if len(Y) else Y
    col = _colorize(opts.color, rgb[yi, xi], ynorm)
    bri = np.clip((0.22 + 0.78 * tv ** 1.1) * opts.brightness, 0, 1.6).astype(np.float32)
    meta = {"method": sm.method, "note": sm.note, "face_detected": face is not None,
            "count": len(pos), "capped": bool(capped), "outline": int(is_outline.sum()),
            # working-image pixel (u, v) -> world: x = (u - ox) * sc, y = -(v - oy) * sc + center_y
            "image_size": (W0, H0), "crop": tuple(int(v) for v in box), "scale": float(sc),
            "origin": (float(box[0] + w / 2 + shift_x / sc), float(box[1] + h / 2 - shift_y / sc)),
            "face_box": tuple(int(v) for v in face_box0)}
    return PointSet(pos, col.astype(np.float32), bri, float(s_img * sc), meta)
