# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Static scenery generated once per resolution: sky, stars, Milky Way, haze, city skyline."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Tuple

import numpy as np
from PIL import Image, ImageFilter

COLORKEY = (1, 2, 3)


@dataclass
class Skyline:
    layers: List[np.ndarray]            # RGBX arrays (h, w_wide, 4), colorkey = transparent
    y0: List[int]                       # top row on screen
    parallax: List[float]               # px shift per radian of yaw
    beacons: List[Tuple[int, int, int]] = field(default_factory=list)  # (layer, x, y) aviation lights


def sky_background(W: int, H: int, rng: np.random.Generator) -> np.ndarray:
    """Night gradient + city glow + haze band + Milky Way, dithered against banding. (H,W,4) uint8."""
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    x = np.linspace(-1, 1, W, dtype=np.float32)[None, :, None]
    top = np.array([2, 3, 10], np.float32)
    mid = np.array([7, 8, 26], np.float32)
    low = np.array([26, 16, 52], np.float32)
    g = np.where(y < 0.6, top + (mid - top) * (y / 0.6), mid + (low - mid) * np.clip((y - 0.6) / 0.4, 0, 1) ** 1.5)
    # warm city glow above the horizon + atmospheric haze band
    glow = np.exp(-((1 - y) / 0.16) ** 2) * (1 - 0.3 * x ** 2)
    g = g + glow * np.array([38, 20, 14], np.float32)
    haze = np.exp(-((y - 0.86) / 0.07) ** 2)
    g = g + haze * np.array([10, 10, 18], np.float32)
    # Milky Way: blurred noise along a diagonal band
    sw, sh = max(8, W // 8), max(8, H // 8)
    nz = rng.random((sh, sw)).astype(np.float32)
    nz = np.asarray(Image.fromarray((nz * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5))
                    .resize((W, H), Image.BILINEAR)).astype(np.float32) / 255
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, W, dtype=np.float32)[None, :]
    band = np.exp(-((yy - 0.15 - 0.45 * xx) / 0.12) ** 2) * (yy < 0.8)
    mw = band * np.clip(nz - 0.3, 0, 1) * 16
    g = g + mw[..., None] * np.array([0.7, 0.75, 1.0], np.float32)
    # vignette
    g *= (1 - 0.35 * np.clip(x ** 2 + ((y - 0.5) * 2) ** 2 - 0.4, 0, 1))
    g = g + rng.uniform(-0.8, 0.8, (H, W, 1)).astype(np.float32)   # dither
    out = np.zeros((H, W, 4), np.uint8)
    out[..., :3] = np.clip(np.broadcast_to(g, (H, W, 3)), 0, 255).astype(np.uint8)
    return out


@dataclass
class Stars:
    x: np.ndarray
    y: np.ndarray
    bright: np.ndarray
    col: np.ndarray
    phase: np.ndarray
    freq: np.ndarray
    span_w: float


def make_stars(W: int, H: int, rng: np.random.Generator, density: float = 1.0) -> Stars:
    span = W * 1.5
    n = int(span * H / 4200 * density)
    x = rng.uniform(0, span, n).astype(np.float32)
    # more stars along the Milky Way band
    y = rng.uniform(0, H * 0.82, n).astype(np.float32)
    mag = rng.random(n) ** 3.2
    bright = (20 + 200 * mag).astype(np.float32)
    temp = rng.random(n)
    col = np.where(temp[:, None] < 0.2, [1.0, 0.85, 0.7], np.where(temp[:, None] > 0.8, [0.75, 0.85, 1.0],
                                                                     [1.0, 1.0, 1.0])).astype(np.float32)
    return Stars(x, y, bright, col, rng.uniform(0, 6.283, n).astype(np.float32),
                 rng.uniform(1.0, 3.5, n).astype(np.float32), span)


def make_skyline(W: int, H: int, rng: np.random.Generator) -> Skyline:
    """Two parallax layers of buildings with lit windows, street glow and aviation beacons."""
    layers, y0s, par, beacons = [], [], [], []
    wide = int(W * 1.3) + 8
    for li, (hmin, hmax, shade, lit_p, plx) in enumerate([
        (0.04, 0.10, (14, 14, 32), 0.06, 0.25 * W),   # far layer: hazy, bluish, few lights
        (0.015, 0.065, (3, 3, 8), 0.16, 0.55 * W),    # near layer: dark, more windows
    ]):
        lh = int(H * (hmax + 0.05))
        arr = np.zeros((lh, wide, 4), np.uint8)
        arr[..., 0], arr[..., 1], arr[..., 2] = COLORKEY
        base = lh - int(H * 0.035) if li == 0 else lh
        x = 0
        win = max(2, W // 400)
        while x < wide:
            bw = int(rng.uniform(0.03, 0.085) * W)
            bh = int(rng.uniform(hmin, hmax) * H)
            top = max(0, base - bh)
            x1 = min(wide, x + bw)
            # building body with vertical street-light glow at its foot
            ramp = np.linspace(0, 1, base - top, dtype=np.float32)[:, None, None] if base > top else None
            if ramp is not None:
                body = np.array(shade, np.float32) + ramp ** 3 * np.array([16, 9, 4], np.float32)
                arr[top:base, x:x1, :3] = body.astype(np.uint8)
            # rim light on the roof edge from the city glow
            arr[top:top + 1, x:x1, :3] = np.array(shade) + np.array([22, 16, 22])
            # windows
            step_y, step_x = max(5, int(H * 0.008)), max(5, int(W * 0.011))
            lit_bias = rng.uniform(0.4, 1.6)
            warm = rng.random() < 0.75
            for wy in range(top + 5, base - 4, step_y):
                for wx in range(x + 3, x1 - 3, step_x):
                    if rng.random() < lit_p * lit_bias:
                        c = (np.array([255, 196, 120]) if warm else np.array([170, 205, 255])) * rng.uniform(0.45, 1.0)
                        if li == 0:
                            c = c * 0.45 + np.array(shade) * 0.5
                        arr[wy:wy + win, wx:wx + win, :3] = np.clip(c, 0, 255).astype(np.uint8)
            if li == 1 and bh > 0.045 * H and rng.random() < 0.6:
                ax = x + bw // 2
                ah = int(H * 0.012)
                arr[max(0, top - ah):top, ax:ax + 1, :3] = 6
                beacons.append((li, ax, max(0, top - ah)))
            x = x1 + int(rng.uniform(0, 0.008) * W)
        if li == 1:
            arr[base - 2:, :, :3] = 2
        # ensure no legitimate pixel collides with the colour key
        key = (arr[..., 0] == COLORKEY[0]) & (arr[..., 1] == COLORKEY[1]) & (arr[..., 2] == COLORKEY[2])
        body = ~key
        arr[body & (arr[..., 2] == COLORKEY[2]) & (arr[..., 0] == COLORKEY[0]), 2] = 4
        layers.append(arr)
        y0s.append(H - lh if li == 1 else H - lh - int(H * 0.012))
        par.append(plx)
    return Skyline(layers, y0s, par, beacons)


def beacon_on(t: float, i: int) -> float:
    """Aviation light blink pattern: 1 Hz flash with per-light offset."""
    ph = (t * 0.9 + i * 0.37) % 1.0
    return math.exp(-ph * 14)
