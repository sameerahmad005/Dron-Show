# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Frame compositor.

Design (measured, see README "Performance"): every full-frame operation runs inside SDL via
pygame surfaces that *share memory* with NumPy arrays (``pygame.image.frombuffer``), so

* trail decay is one SIMD multiply blit instead of a NumPy LUT gather,
* drones are splatted straight into the trail buffer with ``np.maximum.at`` (only touched
  pixels are written, nothing is allocated at frame size),
* bloom is a down-sampled pyramid (smoothscale + box blur) added back with SDL blits,
* the finished frame is an RGBX NumPy buffer that is piped to FFmpeg without a copy.

Nothing here needs a display: rendering works headless (servers, CI).
"""
from __future__ import annotations

import os

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame as pg  # noqa: E402

from .config import Quality  # noqa: E402
from .scene import COLORKEY, Skyline, Stars, beacon_on  # noqa: E402


def _taps(n: int):
    if n <= 1:
        return np.zeros(1, np.int32), np.zeros(1, np.int32)
    r = 1 if n <= 9 else 2
    dx, dy = np.meshgrid(np.arange(-r, r + 1), np.arange(-r, r + 1))
    keep = (dx ** 2 + dy ** 2) <= (2 if r == 1 else 5)   # 3x3 square or 21-tap disc
    return dx[keep].astype(np.int32), dy[keep].astype(np.int32)


class Renderer:
    def __init__(self, width: int, height: int, quality: Quality, background: np.ndarray, stars: Stars,
                 skyline: Skyline, ring: int = 3):
        self.W, self.H, self.q = width, height, quality
        W, H = width, height
        self.trail_np = np.zeros((H, W, 4), np.uint8)
        self.trail = pg.image.frombuffer(self.trail_np, (W, H), "RGBX")
        self.trail_flat = self.trail_np.reshape(-1, 4)
        self.chan = [self.trail_flat[:, c] for c in range(3)]
        self.bg_np = background
        self.bg = pg.image.frombuffer(self.bg_np, (W, H), "RGBX")
        self.ring_np = [np.zeros((H, W, 4), np.uint8) for _ in range(max(1, ring))]
        self.ring = [pg.image.frombuffer(a, (W, H), "RGBX") for a in self.ring_np]
        self.ring_i = 0
        self.stars = stars
        self.sky = skyline
        self.sky_surf = []
        for arr in skyline.layers:
            s = pg.image.frombuffer(arr, (arr.shape[1], arr.shape[0]), "RGBX")
            s.set_colorkey(COLORKEY, pg.RLEACCEL)
            self.sky_surf.append(s)
        self.bloom_levels = quality.bloom_levels
        self.full_up = quality.bloom_full_res_upscale
        b1 = (max(2, W // 4), max(2, H // 4))
        b2 = (max(2, W // 16), max(2, H // 16))
        self.s4 = pg.Surface(b1, 0, self.trail)
        self.s16 = pg.Surface(b2, 0, self.trail)
        self.s16u = pg.Surface(b1, 0, self.trail)
        self.half = pg.Surface((max(2, W // 2), max(2, H // 2)), 0, self.trail)
        self.full = pg.Surface((W, H), 0, self.trail)
        self.r1 = max(1, int(round(W / 360)))
        self.r2 = max(1, int(round(W / 720)))
        self.set_taps(quality.taps)
        self.bloom_gain = 190
        self.decay_byte = 0
        self.set_decay(quality.trail_decay, 30)

    # -- quality knobs (also used by adaptive live quality) ------------------------------------
    def set_taps(self, n: int):
        self.taps_n = n
        self.DX, self.DY = _taps(n)
        self.sigma_cap = 0.55 if n <= 1 else (0.8 if n <= 9 else 1.35)

    def set_decay(self, decay_at_30fps: float, fps: float):
        d = decay_at_30fps ** (30.0 / max(fps, 1.0))
        self.decay_byte = int(np.clip(d * 256, 0, 255))

    def clear(self):
        self.trail_np[:] = 0

    # -- drawing ----------------------------------------------------------------------------------
    def begin(self):
        if self.decay_byte <= 0:
            self.trail_np[:] = 0
        else:
            self.trail.fill((self.decay_byte,) * 3, special_flags=pg.BLEND_RGB_MULT)

    def splat(self, sx, sy, rgb, inten, sigma):
        """Gaussian, sub-pixel anti-aliased light points. rgb (m,3) 0..1, inten (m,), sigma (m,) px."""
        m = len(sx)
        if m == 0:
            return
        W, H = self.W, self.H
        vis = (sx > -3) & (sx < W + 3) & (sy > -3) & (sy < H + 3) & (inten > 0.004)
        if not vis.all():
            sx, sy, rgb, inten = sx[vis], sy[vis], rgb[vis], inten[vis]
            sigma = sigma[vis] if np.ndim(sigma) else sigma
        if not len(sx):
            return
        val = rgb * (np.minimum(inten, 4.0) * 255.0)[:, None]
        if self.taps_n <= 1:
            ix = sx.astype(np.int32)
            iy = sy.astype(np.int32)
            ok = (ix >= 0) & (ix < W) & (iy >= 0) & (iy < H)
            idx = (iy[ok] * W + ix[ok])
            v = np.minimum(val[ok], 255).astype(np.uint8)
            for c in range(3):
                np.maximum.at(self.chan[c], idx, v[:, c])
            return
        ix = np.floor(sx).astype(np.int32)
        iy = np.floor(sy).astype(np.int32)
        fx = (sx - ix - 0.5).astype(np.float32)
        fy = (sy - iy - 0.5).astype(np.float32)
        sig = np.minimum(np.asarray(sigma, np.float32), self.sigma_cap)
        inv = (-0.5 / (sig * sig)).astype(np.float32)
        if np.ndim(inv):
            inv = inv[:, None]
        ddx = self.DX[None, :] - fx[:, None]
        ddy = self.DY[None, :] - fy[:, None]
        w = np.exp((ddx * ddx + ddy * ddy) * inv)
        px = ix[:, None] + self.DX[None, :]
        py = iy[:, None] + self.DY[None, :]
        ok = (w > 0.035) & (px >= 0) & (px < W) & (py >= 0) & (py < H)
        idx = (py * W + px)[ok]
        wv = w[ok]
        rows = np.nonzero(ok)[0]
        for c in range(3):
            v = np.minimum(val[rows, c] * wv, 255).astype(np.uint8)
            np.maximum.at(self.chan[c], idx, v)

    def draw_stars(self, t: float, yaw: float, pitch: float, dim: float = 1.0):
        s = self.stars
        if not len(s.x):
            return
        shift_x = -yaw * self.W * 0.9 + (s.span_w - self.W) / 2
        x = (s.x - shift_x) % s.span_w
        y = s.y + pitch * self.H * 0.6
        tw = 0.6 + 0.4 * np.sin(s.freq * t + s.phase)
        b = s.bright * tw * dim
        self.splat(x.astype(np.float32), y.astype(np.float32), s.col, (b / 255.0).astype(np.float32), 0.5)

    # -- composite ----------------------------------------------------------------------------------
    def compose(self, yaw: float = 0.0, sky_flash: float = 0.0, fade: float = 1.0, t: float = 0.0) -> np.ndarray:
        out = self.ring[self.ring_i]
        out_np = self.ring_np[self.ring_i]
        self.ring_i = (self.ring_i + 1) % len(self.ring)
        out.blit(self.bg, (0, 0))
        if sky_flash > 0.002:
            f = int(min(sky_flash, 1.0) * 22)
            out.fill((f, int(f * 0.8), int(f * 0.7)), special_flags=pg.BLEND_RGB_ADD)
        out.blit(self.trail, (0, 0), special_flags=pg.BLEND_RGB_ADD)
        if self.bloom_levels > 0:
            pg.transform.smoothscale(self.trail, self.s4.get_size(), self.s4)
            b = pg.transform.box_blur(self.s4, self.r1)
            if self.bloom_levels > 1:
                pg.transform.smoothscale(b, self.s16.get_size(), self.s16)
                b2 = pg.transform.gaussian_blur(self.s16, self.r2 + 1)
                pg.transform.smoothscale(b2, self.s16u.get_size(), self.s16u)
                b.blit(self.s16u, (0, 0), special_flags=pg.BLEND_RGB_ADD)
            if self.full_up:
                pg.transform.smoothscale(b, (self.W, self.H), self.full)
            else:
                pg.transform.smoothscale(b, self.half.get_size(), self.half)
                pg.transform.scale(self.half, (self.W, self.H), self.full)
            self.full.fill((self.bloom_gain,) * 3, special_flags=pg.BLEND_RGB_MULT)
            out.blit(self.full, (0, 0), special_flags=pg.BLEND_RGB_ADD)
        # skyline layers with parallax
        for li, (surf, y0, plx) in enumerate(zip(self.sky_surf, self.sky.y0, self.sky.parallax)):
            off = int((surf.get_width() - self.W) / 2 + yaw * plx)
            off = max(0, min(surf.get_width() - self.W, off))
            out.blit(surf, (0, y0), area=pg.Rect(off, 0, self.W, surf.get_height()))
        for i, (li, bx, by) in enumerate(self.sky.beacons):
            lvl = beacon_on(t, i)
            if lvl < 0.05:
                continue
            surf = self.sky_surf[li]
            off = int((surf.get_width() - self.W) / 2 + yaw * self.sky.parallax[li])
            off = max(0, min(surf.get_width() - self.W, off))
            x, y = bx - off, self.sky.y0[li] + by
            if 0 <= x < self.W:
                r = max(1, self.W // 540)
                c = (int(255 * lvl), int(40 * lvl), int(30 * lvl))
                pg.draw.circle(out, (c[0] // 4, c[1] // 4, c[2] // 4), (x, y), r * 4)
                pg.draw.circle(out, c, (x, y), r)
        if fade < 0.999:
            f = int(max(0.0, fade) * 255)
            out.fill((f, f, f), special_flags=pg.BLEND_RGB_MULT)
        return out_np

    def surface_for(self, arr: np.ndarray):
        for a, s in zip(self.ring_np, self.ring):
            if a is arr:
                return s
        return pg.image.frombuffer(arr, (self.W, self.H), "RGBX")
