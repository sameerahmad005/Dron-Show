# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Drone formations.

Every formation owns exactly ``n`` drone slots. Slots a shape does not need are *hidden*
(brightness 0) and parked behind visible drones, exactly like unused drones in a real show.
Per-drone arrays listed in ``per_drone`` are permuted together by the choreographer so that
transitions pair drones with nearby targets.
"""
from __future__ import annotations

import csv
import json
import math
import os
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional, Tuple

import numpy as np
from PIL import Image

from .errors import ConfigError
from .mathutil import fibonacci_sphere, fit_count, hash01, rot_x, rot_y, rot_z
from .portrait import PointSet
from .shapes2d import count_for_spacing, image_mask, mask_points, text_mask, text_points

WHITE = np.array([0.95, 0.96, 1.0], np.float32)
GOLD = np.array([1.0, 0.78, 0.38], np.float32)


@dataclass
class FormationContext:
    n: int
    rng: np.random.Generator
    half_w: float = 0.5               # visible half-width in world units at depth 0
    half_h: float = 0.89
    theme: Tuple[float, float, float] = (0.35, 0.62, 1.0)
    portrait: Optional[PointSet] = None
    caption: Optional[str] = None
    caption_points: Optional[np.ndarray] = None
    text: Optional[str] = None
    logo_path: Optional[str] = None
    custom_path: Optional[str] = None
    beat: Callable[[float], float] = field(default=lambda t: 0.0)

    @property
    def theme_rgb(self) -> np.ndarray:
        return np.array(self.theme, np.float32)


class Formation:
    name = "formation"
    per_drone = ("base", "col", "bri")
    spin = 0.0          # yaw rad/s
    tilt = 0.0          # pitch rad
    center = (0.0, 0.0, 0.0)

    def __init__(self, ctx: FormationContext):
        self.ctx = ctx
        self.n = ctx.n
        self.base = np.zeros((self.n, 3), np.float32)
        self.col = np.ones((self.n, 3), np.float32)
        self.bri = np.ones(self.n, np.float32)
        self._a = np.empty((self.n, 3), np.float32)
        self._b = np.empty((self.n, 3), np.float32)
        self.build()

    def build(self):
        raise NotImplementedError

    # -- helpers -------------------------------------------------------------------------
    def _set_points(self, pts: np.ndarray, col: Optional[np.ndarray] = None, bri: Optional[np.ndarray] = None):
        """Fill the n slots from an arbitrary point cloud (subsample or hide extras)."""
        pos, vis, src = fit_count(pts.astype(np.float32), self.n, self.ctx.rng)
        self.base = pos
        c = np.ones((self.n, 3), np.float32)
        b = np.zeros(self.n, np.float32)
        if col is not None and len(col):
            c[vis] = col[src[vis]]
            c[~vis] = c[vis].mean(0) if vis.any() else 1.0
        if bri is not None and len(bri):
            b[vis] = bri[src[vis]]
        else:
            b[vis] = 0.75
        self.col, self.bri = c, b

    def permute(self, idx: np.ndarray):
        for k in self.per_drone:
            setattr(self, k, getattr(self, k)[idx])

    def positions(self, t: float) -> np.ndarray:
        p = rot_y(self.base, self.spin * t, self._a) if self.spin else self.base
        if self.tilt:
            p = rot_x(p, self.tilt, self._b)
        if any(self.center):
            out = self._b if p is not self._b else self._a
            np.add(p, np.asarray(self.center, np.float32), out=out)
            return out
        return p

    def colors(self, t: float) -> np.ndarray:
        return self.col

    def brightness(self, t: float) -> np.ndarray:
        return self.bri


# ---------------------------------------------------------------------------
class Ground(Formation):
    """Launch pads spread along the skyline (behind the buildings). Standby lights dim."""
    name = "ground"

    def build(self):
        r, n = self.ctx.rng, self.n
        hw = min(self.ctx.half_w * 0.95, 1.6)
        y0 = -self.ctx.half_h * 1.12
        rows = max(1, int(math.sqrt(n / 8)))
        x = r.uniform(-hw, hw, n)
        z = (r.integers(0, rows, n) / max(rows, 1)) * 0.7 - 0.15 + r.uniform(-0.01, 0.01, n)
        self.base = np.stack([x, np.full(n, y0) + r.uniform(0, 0.01, n), z], 1).astype(np.float32)
        self.col = np.tile(np.array([1.0, 0.45, 0.35], np.float32), (n, 1))  # red standby LEDs
        self.bri = np.full(n, 0.06, np.float32)


class Vortex(Formation):
    """Funnel vortex (Rankine-like: angular speed falls off with radius), drifting slowly."""
    name = "vortex"
    per_drone = ("base", "col", "bri", "h", "r", "th", "ph")

    def build(self):
        r, n = self.ctx.rng, self.n
        self.h = r.random(n).astype(np.float32) ** 0.85
        self.r = (0.05 + 0.40 * self.h ** 1.25 + r.normal(0, 0.025, n)).astype(np.float32)
        self.r = np.abs(self.r)
        self.th = r.uniform(0, 2 * np.pi, n).astype(np.float32)
        self.ph = r.uniform(0, 2 * np.pi, n).astype(np.float32)
        T = self.ctx.theme_rgb
        mix = r.random(n)[:, None]
        self.col = np.where(mix < 0.45, T, np.where(mix < 0.8, 0.5 * T + 0.5 * WHITE, WHITE)).astype(np.float32)
        self.bri = (0.45 + 0.25 * r.random(n)).astype(np.float32)
        self.base = self.positions(0.0).copy()

    def positions(self, t):
        om = 0.65 / (0.12 + self.r)
        th = self.th + om * t
        y = -0.42 + 0.86 * self.h + 0.03 * np.sin(1.7 * t + self.ph)
        out = self._a
        out[:, 0] = self.r * np.cos(th) + 0.10 * math.sin(0.5 * t) * self.h
        out[:, 1] = y
        out[:, 2] = self.r * np.sin(th)
        return out


class Sphere(Formation):
    name = "sphere"
    tilt = 0.32
    radius = 0.36

    def build(self):
        p = fibonacci_sphere(self.n)
        self.base = p * self.radius
        T = self.ctx.theme_rgb
        lat = (p[:, 1] + 1) / 2 if self.n else p[:, 1]
        self.col = (T + (WHITE - T) * (0.35 + 0.4 * lat[:, None])).astype(np.float32)
        band = (np.abs(np.sin(np.arccos(np.clip(p[:, 1], -1, 1)) * 6)) > 0.93) if self.n else np.zeros(0, bool)
        self.col[band] = GOLD
        self.bri = np.full(self.n, 0.55, np.float32)

    def positions(self, t):
        s = 1 + 0.015 * math.sin(2.2 * t) + 0.02 * self.ctx.beat(t)
        p = rot_y(self.base, 0.75 * t, self._a)
        p = rot_x(p, self.tilt, self._b)
        np.multiply(p, s, out=p)
        p[:, 1] += 0.03
        return p


class DoubleSphere(Formation):
    name = "double_sphere"
    per_drone = ("base", "col", "bri", "layer")

    def build(self):
        n = self.n
        ni = int(n * 0.34)
        inner = fibonacci_sphere(ni) * 0.19
        outer = fibonacci_sphere(n - ni) * 0.38
        self.base = np.concatenate([inner, outer]).astype(np.float32)
        self.layer = np.concatenate([np.zeros(ni, bool), np.ones(n - ni, bool)])
        T = self.ctx.theme_rgb
        self.col = np.where(self.layer[:, None], T, GOLD).astype(np.float32)
        self.bri = np.where(self.layer, 0.55, 0.75).astype(np.float32)

    def positions(self, t):
        a = rot_y(self.base, 0.8 * t, self._a)
        a = rot_x(a, 0.5, self._b).copy()
        b = rot_y(self.base, -1.1 * t, self._a)
        b = rot_z(rot_x(b, -0.4, self._b), 0.6 * math.sin(0.3 * t), self._a)
        out = self._b
        out[:] = np.where(self.layer[:, None], a, b)
        out[:, 1] += 0.03
        return out


class Spiral(Formation):
    name = "spiral"
    tilt = 0.95
    spin = 0.45

    def build(self):
        r, n = self.ctx.rng, self.n
        arms = 3
        u = r.random(n) ** 0.7
        arm = r.integers(0, arms, n)
        ang = u * 3.6 * np.pi + arm * 2 * np.pi / arms
        rad = 0.03 + 0.44 * u
        jitter = r.normal(0, 1, (n, 2)) * (0.018 + 0.02 * u)[:, None]
        x = rad * np.cos(ang) + jitter[:, 0]
        z = rad * np.sin(ang) + jitter[:, 1]
        y = r.normal(0, 0.012 * (1 - u) + 0.004, n)
        self.base = np.stack([x, y, z], 1).astype(np.float32)
        T = self.ctx.theme_rgb
        core = np.array([1.0, 0.9, 0.7], np.float32)
        self.col = (core + (T - core) * np.clip(u * 1.4, 0, 1)[:, None]).astype(np.float32)
        self.bri = (0.8 - 0.3 * u).astype(np.float32)

    def positions(self, t):
        p = rot_y(self.base, self.spin * t, self._a)
        p = rot_x(p, self.tilt, self._b)
        p[:, 1] += 0.03
        return p


class Helix(Formation):
    """DNA double helix: two backbones plus base-pair rungs."""
    name = "helix"
    spin = 0.9

    def build(self):
        r, n = self.ctx.rng, self.n
        n_r = int(n * 0.3)
        n_b = n - n_r
        u = (np.arange(n_b) + 0.5) / max(n_b, 1)
        strand = np.arange(n_b) % 2
        turns = 3.0
        a = u * turns * 2 * np.pi + strand * np.pi
        R = 0.17
        bb = np.stack([R * np.cos(a), u * 1.0 - 0.5, R * np.sin(a)], 1)
        bb += r.normal(0, 0.006, bb.shape)
        n_rungs = 24
        k = r.integers(0, n_rungs, n_r)
        s = r.random(n_r)
        ur = (k + 0.5) / n_rungs
        ar = ur * turns * 2 * np.pi
        p0 = np.stack([R * np.cos(ar), ur - 0.5, R * np.sin(ar)], 1)
        p1 = np.stack([R * np.cos(ar + np.pi), ur - 0.5, R * np.sin(ar + np.pi)], 1)
        rung = p0 + (p1 - p0) * s[:, None]
        self.base = np.concatenate([bb, rung]).astype(np.float32)
        T = self.ctx.theme_rgb
        violet = np.array([0.72, 0.45, 1.0], np.float32)
        cb = np.where(strand[:, None] == 0, T, violet)
        cr = np.where((s < 0.5)[:, None], GOLD, WHITE)
        self.col = np.concatenate([cb, cr]).astype(np.float32)
        self.bri = np.concatenate([np.full(n_b, 1.0), np.full(n_r, 0.75)]).astype(np.float32)

    def positions(self, t):
        p = rot_y(self.base, self.spin * t, self._a)
        p = rot_z(p, 0.12, self._b)
        p[:, 1] += 0.03
        return p


def _heart_mask(res=400):
    yy, xx = np.mgrid[0:res, 0:res]
    x = (xx / res - 0.5) * 2.6
    y = -(yy / res - 0.5) * 2.6 + 0.15
    v = (x * x + y * y - 1) ** 3 - x * x * y ** 3
    return Image.fromarray(((v <= 0) * 255).astype(np.uint8))


def _star_mask(res=400, points=5):
    from PIL import ImageDraw
    img = Image.new("L", (res, res), 0)
    c = res / 2
    poly = []
    for k in range(points * 2):
        rr = (0.48 if k % 2 == 0 else 0.2) * res
        a = -math.pi / 2 + k * math.pi / points
        poly.append((c + rr * math.cos(a), c + rr * math.sin(a)))
    ImageDraw.Draw(img).polygon(poly, fill=255)
    return img


class _MaskFormation(Formation):
    """Fills a 2-D mask with a lattice sized for ~n drones, extruded slightly in depth."""
    size = (0.8, 0.8)
    depth = 0.04

    def mask(self) -> Image.Image:
        raise NotImplementedError

    def palette(self, pts) -> np.ndarray:
        return np.tile(self.ctx.theme_rgb, (len(pts), 1))

    def build(self):
        if self.n == 0:
            return
        m = self.mask()
        sw, sh = self.size
        sp = count_for_spacing(m, self.n, sw, sh)
        pts = mask_points(m, sp, sw, sh, (0.0, 0.03), 0.0)
        pts[:, 2] = self.ctx.rng.uniform(-self.depth, self.depth, len(pts)) * 0.4
        self._set_points(pts, self.palette(pts))


class Heart(_MaskFormation):
    name = "heart"
    size = (0.82, 0.74)

    def mask(self):
        return _heart_mask()

    def palette(self, pts):
        top, bottom = np.array([1.0, 0.42, 0.62]), np.array([0.92, 0.12, 0.3])
        yn = (pts[:, 1] - pts[:, 1].min()) / max(np.ptp(pts[:, 1]), 1e-6) if len(pts) else pts[:, 1]
        return (bottom + (top - bottom) * yn[:, None]).astype(np.float32)

    def positions(self, t):
        b = self.ctx.beat(t)
        beat = 1 + 0.035 * max(0.0, math.sin(t * 2 * math.pi * 1.1)) ** 8 + 0.02 * b
        p = rot_y(self.base, 0.35 * math.sin(0.6 * t), self._a)
        np.multiply(p, beat, out=p)
        return p


class Star(_MaskFormation):
    name = "star"
    size = (0.86, 0.86)
    spin = 0.6

    def mask(self):
        return _star_mask()

    def palette(self, pts):
        d = np.hypot(pts[:, 0], pts[:, 1] - 0.03)
        k = np.clip(d / 0.4, 0, 1)[:, None]
        return (np.array([1.0, 0.95, 0.8]) + (GOLD - np.array([1.0, 0.95, 0.8])) * k).astype(np.float32)


class Wave(Formation):
    name = "wave"
    per_drone = ("base", "col", "bri")

    def build(self):
        n = self.n
        if n == 0:
            return
        aspect = 1.6
        cols = max(1, int(math.sqrt(n * aspect)))
        rows = max(1, int(math.ceil(n / cols)))
        gx, gz = np.meshgrid(np.linspace(-0.6, 0.6, cols), np.linspace(-0.4, 0.4, rows))
        pts = np.stack([gx.ravel(), np.zeros(gx.size), gz.ravel()], 1)[:n]
        self.base = pts.astype(np.float32)
        self.col = np.tile(self.ctx.theme_rgb, (n, 1))
        self.bri = np.full(n, 0.7, np.float32)

    def positions(self, t):
        x, z = self.base[:, 0], self.base[:, 2]
        y = 0.07 * np.sin(7 * x - 2.2 * t) + 0.04 * np.sin(9 * z + 1.3 * t) + 0.02 * np.sin(13 * (x + z) - 3 * t)
        out = self._a
        out[:, 0], out[:, 1], out[:, 2] = x, y, z
        p = rot_x(out, 0.55, self._b)
        p[:, 1] += 0.0
        return p

    def colors(self, t):
        T = self.ctx.theme_rgb
        y = self._a[:, 1]
        k = np.clip((y + 0.1) / 0.2, 0, 1)[:, None]
        return (T * 0.75 + (WHITE - T * 0.75) * k).astype(np.float32)


class Text(Formation):
    name = "text"

    def build(self):
        txt = self.ctx.text or self.ctx.caption or "DRONE SHOW"
        m = text_mask(txt)
        if m is None or self.n == 0:
            self._set_points(np.zeros((0, 3), np.float32))
            return
        w = min(self.ctx.half_w * 1.8, 1.6)
        h = min(0.5, w * m.size[1] / m.size[0])
        sp = count_for_spacing(m, self.n, w, h)
        pts = mask_points(m, sp, w, h, (0.0, 0.03))
        self._set_points(pts, np.tile(0.4 * self.ctx.theme_rgb + 0.6 * WHITE, (len(pts), 1)))

    def positions(self, t):
        p = rot_y(self.base, 0.18 * math.sin(0.5 * t), self._a)
        return p


class Logo(_MaskFormation):
    name = "logo"
    size = (0.85, 0.85)

    def mask(self):
        path = self.ctx.logo_path or default_logo_path()
        try:
            return image_mask(path)
        except Exception as e:
            raise ConfigError(f"Cannot read logo image {path}: {e}") from e

    def positions(self, t):
        return rot_y(self.base, 0.3 * math.sin(0.45 * t), self._a)


class Portrait(Formation):
    name = "portrait"

    def build(self):
        ps = self.ctx.portrait
        if ps is None:
            raise ConfigError("Portrait formation needs a photo")
        self._set_points(ps.pos, ps.col, ps.bri)

    def positions(self, t):
        # tiny GPS-hover jitter (real drones never sit perfectly still)
        out = self._a
        np.copyto(out, self.base)
        if self.n:
            ph = self._phase()
            out[:, 0] += 0.0012 * np.sin(2.0 * t + ph)
            out[:, 1] += 0.0012 * np.cos(2.3 * t + 2 * ph)
        return out

    def _phase(self):
        if getattr(self, "_ph", None) is None or len(self._ph) != self.n:
            self._ph = hash01(np.arange(self.n), 3.1) * 6.283
        return self._ph

    def permute(self, idx):
        super().permute(idx)
        self._ph = None


class Caption(Portrait):
    """Final shot: portrait lifted slightly with a drone-lettered caption beneath."""
    name = "caption"

    def build(self):
        ps = self.ctx.portrait
        cap = self.ctx.caption_points
        if ps is None:
            raise ConfigError("Caption formation needs a portrait")
        pos = ps.pos * 0.9 + np.array([0, 0.07, 0], np.float32)
        col, bri = ps.col, ps.bri
        if cap is not None and len(cap):
            tcol = np.tile(0.5 * self.ctx.theme_rgb + 0.5 * np.array([1.0, 0.85, 0.6]), (len(cap), 1))
            pos = np.concatenate([pos, cap])
            col = np.concatenate([col, tcol.astype(np.float32)])
            bri = np.concatenate([bri, np.full(len(cap), 1.0, np.float32)])
        self._set_points(pos, col, bri)


class Custom(Formation):
    """User-defined: JSON {"points": [[x,y,z],...], "colors": [[r,g,b],...], "spin": 0.3},
    CSV rows ``x,y,z[,r,g,b]`` or any image (silhouette is filled with drones)."""
    name = "custom"

    def build(self):
        path = self.ctx.custom_path
        if not path or not os.path.isfile(path):
            raise ConfigError(f"Custom formation file not found: {path}")
        ext = os.path.splitext(path)[1].lower()
        cols = None
        try:
            if ext == ".json":
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                pts = np.asarray(data["points"], np.float64)
                if "colors" in data:
                    cols = np.asarray(data["colors"], np.float64)
                self.spin = float(data.get("spin", 0.3))
            elif ext == ".csv":
                rows = []
                with open(path, newline="", encoding="utf-8") as f:
                    for row in csv.reader(f):
                        if not row or row[0].strip().startswith("#"):
                            continue
                        try:
                            rows.append([float(v) for v in row])
                        except ValueError:
                            continue  # header line
                arr = np.asarray(rows, np.float64)
                pts = arr[:, :3] if arr.ndim == 2 and arr.shape[1] >= 3 else np.zeros((0, 3))
                if arr.ndim == 2 and arr.shape[1] >= 6:
                    cols = arr[:, 3:6]
                self.spin = 0.3
            else:
                m = image_mask(path)
                sp = count_for_spacing(m, max(self.n, 1), 0.85, 0.85)
                pts = mask_points(m, sp, 0.85, 0.85, (0.0, 0.03))
                self.spin = 0.0
        except ConfigError:
            raise
        except Exception as e:
            raise ConfigError(f"Invalid custom formation {os.path.basename(path)}: {e}") from e
        if pts.ndim != 2 or pts.shape[1] < 2 or len(pts) == 0:
            raise ConfigError("Custom formation must contain at least one point with x,y[,z]")
        if pts.shape[1] == 2:
            pts = np.concatenate([pts, np.zeros((len(pts), 1))], 1)
        pts = pts[:, :3]
        if not np.isfinite(pts).all():
            raise ConfigError("Custom formation contains non-numeric coordinates")
        # normalise into an 0.85-unit box centred on the formation area
        c = (pts.max(0) + pts.min(0)) / 2
        ext = max(float(np.ptp(pts[:, 0])), float(np.ptp(pts[:, 1])), 1e-6)
        pts = (pts - c) * (0.85 / ext)
        pts[:, 1] += 0.03
        if cols is not None:
            cols = np.clip(cols / (255.0 if cols.max() > 1.0 else 1.0), 0, 1)
            if len(cols) != len(pts):
                cols = None
        if cols is None:
            cols = np.tile(self.ctx.theme_rgb, (len(pts), 1))
        self._set_points(pts.astype(np.float32), cols.astype(np.float32))


REGISTRY: Dict[str, type] = {
    "ground": Ground, "vortex": Vortex, "sphere": Sphere, "double_sphere": DoubleSphere,
    "spiral": Spiral, "helix": Helix, "heart": Heart, "star": Star, "wave": Wave, "text": Text,
    "logo": Logo, "portrait": Portrait, "caption": Caption, "custom": Custom,
}


def default_logo_path() -> str:
    return os.path.join(os.path.dirname(__file__), "assets", "logo.png")


def make_formation(name: str, ctx: FormationContext) -> Formation:
    if name not in REGISTRY:
        raise ConfigError(f"Unknown formation {name!r}. Available: {', '.join(REGISTRY)}")
    return REGISTRY[name](ctx)


def caption_points(text: str, portrait: PointSet, half_w: float) -> np.ndarray:
    if not text:
        return np.zeros((0, 3), np.float32)
    sp = max(portrait.spacing * 0.9, 0.004) if portrait is not None and len(portrait) else 0.01
    bottom = float(portrait.pos[:, 1].min() * 0.9 + 0.07) if portrait is not None and len(portrait) else -0.4
    return text_points(text, sp, center_y=bottom - 0.08, max_w=min(0.86, half_w * 1.7), height=0.085)
