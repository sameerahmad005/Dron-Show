# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Fireworks with an analytic (stateless) particle model.

Particles follow closed-form drag + gravity kinematics, so any frame can be rendered at any
time ``t`` (seeking, pausing, restarting and multi-process rendering all give identical
frames), and the sound engine reads the same precomputed launch/burst schedule.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Sequence

import numpy as np

from .mathutil import hash01
from .timeline import Window

STYLES = ("peony", "chrysanthemum", "ring", "willow", "palm", "comet", "strobe", "heart", "crackle")
PALETTE = np.array([[255, 90, 160], [255, 210, 80], [90, 255, 160], [80, 200, 255],
                    [190, 110, 255], [255, 140, 60], [255, 255, 255], [255, 70, 70]], np.float32) / 255
GRAVITY = np.array([0.0, -0.16, 0.0], np.float32)


@dataclass
class Shell:
    launch_t: float
    burst_t: float
    origin: np.ndarray
    burst: np.ndarray
    style: str
    size: float


@dataclass
class FireworkEvent:
    t: float
    kind: str        # "launch" | "burst"
    style: str
    pan: float       # -1 (left) .. 1 (right)
    gain: float


class Fireworks:
    def __init__(self, windows: Sequence[Window], rng: np.random.Generator, half_w: float = 0.5,
                 half_h: float = 0.89, density: float = 1.0, enabled: bool = True):
        self.shells: List[Shell] = []
        self.density = density
        self.half_w, self.half_h = half_w, half_h
        if enabled:
            for w in windows:
                self._schedule(w, rng)
        self._build_particles(rng)

    # -- schedule ---------------------------------------------------------------------------
    def _schedule(self, w: Window, rng):
        t = w.start
        span = w.end - w.start
        finale_at = w.end - min(1.8, span * 0.25)
        weights = np.array([3, 2, 2, 2, 1, 1.5, 1, 1, 1.5])
        weights /= weights.sum()
        while t < w.end:
            n_here = 1 if t < finale_at else 3   # finale barrage
            for _ in range(n_here):
                style = str(rng.choice(STYLES, p=weights))
                depth = rng.uniform(0.9, 1.6)
                vis = (depth + 2.3) / 2.3
                x = rng.uniform(-0.85, 0.85) * self.half_w * vis
                y = rng.uniform(0.15, 0.7) * self.half_h * vis
                origin = np.array([x + rng.uniform(-0.05, 0.05), -self.half_h * vis * 0.98, depth], np.float32)
                rise = rng.uniform(0.9, 1.35)
                launch = t - rise
                self.shells.append(Shell(launch, t, origin, np.array([x, y, depth], np.float32), style,
                                         rng.uniform(0.85, 1.2) * vis))
            t += rng.uniform(0.45, 1.05) / max(w.amount, 0.1) if t < finale_at else rng.uniform(0.3, 0.5)
        self.shells.sort(key=lambda s: s.burst_t)

    def events(self) -> List[FireworkEvent]:
        ev = []
        for s in self.shells:
            pan = float(np.clip(s.burst[0] / max(self.half_w * 2, 1e-3), -1, 1))
            gain = float(np.clip(1.6 / (s.burst[2] + 0.6), 0.4, 1.0))
            ev.append(FireworkEvent(max(0.0, s.launch_t), "launch", s.style, pan, gain * 0.7))
            ev.append(FireworkEvent(s.burst_t, "burst", s.style, pan, gain))
        return sorted(ev, key=lambda e: e.t)

    # -- particles ----------------------------------------------------------------------------
    def _build_particles(self, rng):
        P0, V0, K, LIFE, T0, COL, KIND, SEED = [], [], [], [], [], [], [], []
        for si, s in enumerate(self.shells):
            n = int(200 * self.density * s.size)
            col = PALETTE[rng.integers(0, len(PALETTE))]
            col2 = PALETTE[rng.integers(0, len(PALETTE))]
            sp = 0.55 * s.size
            st = s.style
            kind = 0  # 0 normal, 1 strobe, 2 crackle
            if st in ("peony", "chrysanthemum", "strobe", "crackle"):
                d = rng.normal(size=(n, 3))
                d /= np.linalg.norm(d, axis=1, keepdims=True)
                v = d * sp * rng.uniform(0.85, 1.0, (n, 1))
                life = rng.uniform(1.3, 2.0, n) * (1.3 if st == "chrysanthemum" else 1.0)
                k = np.full(n, 1.6)
                c = np.where((rng.random(n) < 0.5)[:, None], col, col2) if st == "peony" else np.tile(col, (n, 1))
                if st == "strobe":
                    c = np.tile(np.array([1, 1, 1.0]), (n, 1))
                    kind = 1
                if st == "crackle":
                    c = np.tile(np.array([1.0, 0.85, 0.5]), (n, 1))
                    kind = 2
            elif st == "ring":
                n = int(n * 0.6)
                a = np.linspace(0, 2 * np.pi, n, endpoint=False)
                nrm = rng.normal(size=3)
                nrm /= np.linalg.norm(nrm)
                u = np.cross(nrm, [0, 0, 1.0])
                u /= max(np.linalg.norm(u), 1e-6)
                w_ = np.cross(nrm, u)
                v = (np.cos(a)[:, None] * u + np.sin(a)[:, None] * w_) * sp
                life, k, c = np.full(n, 1.6), np.full(n, 1.4), np.tile(col, (n, 1))
            elif st == "willow":
                d = rng.normal(size=(n, 3))
                d /= np.linalg.norm(d, axis=1, keepdims=True)
                v = d * sp * rng.uniform(0.4, 0.9, (n, 1))
                life, k = rng.uniform(2.6, 3.6, n), np.full(n, 2.2)
                c = np.tile(np.array([1.0, 0.76, 0.32]), (n, 1))
            elif st == "palm":
                n = int(n * 0.35)
                arms = 9
                a = (np.arange(n) % arms) / arms * 2 * np.pi
                el = rng.uniform(0.2, 0.9, n)
                d = np.stack([np.cos(a) * np.cos(el), np.sin(el), np.sin(a) * np.cos(el)], 1)
                v = d * sp * rng.uniform(0.9, 1.1, (n, 1))
                life, k = rng.uniform(2.0, 2.6, n), np.full(n, 1.2)
                c = np.tile(np.array([1.0, 0.82, 0.45]), (n, 1))
            elif st == "heart":
                n = int(n * 0.7)
                a = np.linspace(0, 2 * np.pi, n, endpoint=False)
                hx = 16 * np.sin(a) ** 3 / 17
                hy = (13 * np.cos(a) - 5 * np.cos(2 * a) - 2 * np.cos(3 * a) - np.cos(4 * a)) / 17
                v = np.stack([hx, hy, rng.normal(0, 0.04, n)], 1) * sp
                life, k = np.full(n, 1.7), np.full(n, 1.5)
                c = np.tile(np.array([1.0, 0.35, 0.55]), (n, 1))
            else:  # comet: a few bright, slow-fading comets
                n = int(n * 0.12)
                d = rng.normal(size=(n, 3))
                d /= np.linalg.norm(d, axis=1, keepdims=True)
                v = d * sp * 0.8
                life, k, c = np.full(n, 1.8), np.full(n, 1.0), np.tile(col, (n, 1))
            P0.append(np.tile(s.burst, (n, 1)))
            V0.append(v)
            K.append(k)
            LIFE.append(life)
            T0.append(np.full(n, s.burst_t))
            COL.append(c)
            KIND.append(np.full(n, kind))
            SEED.append(np.full(n, si))
        cat = lambda L, shape: np.concatenate(L).astype(np.float32) if L else np.zeros(shape, np.float32)  # noqa
        self.p0, self.v0 = cat(P0, (0, 3)), cat(V0, (0, 3))
        self.k, self.life, self.t0 = cat(K, (0,)), cat(LIFE, (0,)), cat(T0, (0,))
        self.col = cat(COL, (0, 3))
        self.kind = np.concatenate(KIND).astype(np.int8) if KIND else np.zeros(0, np.int8)
        self.idx = np.arange(len(self.t0))
        self._t_end = self.t0 + self.life
        self.burst_times = np.array([s.burst_t for s in self.shells], np.float32)

    @staticmethod
    def kin(p0, v0, k, tau):
        """Closed-form position under linear drag k and gravity."""
        e = (1 - np.exp(-k * tau)) / k
        return p0 + v0 * e[:, None] + GRAVITY * ((tau - e) / k)[:, None]

    def active_count(self, t: float) -> int:
        return int(((self.t0 <= t) & (self._t_end > t)).sum())

    def points(self, t: float, streak: int = 3, streak_dt: float = 0.03):
        """World-space light points: (pos (m,3), col (m,3), intensity (m,))."""
        out_p, out_c, out_i = [], [], []
        # rising shells (comet head + sparks)
        for s in self.shells:
            if s.launch_t <= t < s.burst_t:
                u = (t - s.launch_t) / (s.burst_t - s.launch_t)
                for j in range(4):
                    uj = max(0.0, u - j * 0.035)
                    e = 1 - (1 - uj) ** 2
                    out_p.append(s.origin + (s.burst - s.origin) * e)
                    out_c.append(np.array([1.0, 0.85, 0.6], np.float32))
                    out_i.append(0.9 * (1 - j / 4) * (0.6 + 0.4 * u))
        pos = np.array(out_p, np.float32).reshape(-1, 3)
        col = np.array(out_c, np.float32).reshape(-1, 3)
        inten = np.array(out_i, np.float32)
        act = (self.t0 <= t) & (self._t_end > t)
        if act.any():
            p0, v0, k, life, t0 = self.p0[act], self.v0[act], self.k[act], self.life[act], self.t0[act]
            c, kind, ids = self.col[act], self.kind[act], self.idx[act]
            tau = (t - t0).astype(np.float32)
            fade = np.clip(1 - tau / life, 0, 1) ** 1.4
            flash = 1 + 2.0 * np.exp(-tau * 18)
            base_i = fade * flash
            tw = hash01(ids * 7 + np.floor(t * 24), 1.7)
            base_i = np.where(kind == 1, base_i * (tw > 0.5), base_i)
            base_i = np.where((kind == 2) & (tau / life > 0.6), base_i * (0.3 + 1.7 * (tw > 0.7)), base_i)
            ps, cs, is_ = [pos], [col], [inten]
            for j in range(max(1, streak)):
                tj = np.maximum(tau - j * streak_dt, 0)
                ps.append(self.kin(p0, v0, k, tj))
                cs.append(c)
                is_.append(base_i * (1 - j / max(streak, 1)) ** 1.5)
            pos = np.concatenate(ps)
            col = np.concatenate(cs)
            inten = np.concatenate(is_)
        return pos.astype(np.float32), col.astype(np.float32), inten.astype(np.float32)

    def flash_level(self, t: float) -> float:
        """Sky illumination from recent bursts (for subtle sky lighting)."""
        if not len(self.burst_times):
            return 0.0
        dt = t - self.burst_times
        dt = dt[(dt >= 0) & (dt < 1.0)]
        return float(np.clip(np.exp(-dt * 5).sum() * 0.5, 0, 1)) if len(dt) else 0.0
