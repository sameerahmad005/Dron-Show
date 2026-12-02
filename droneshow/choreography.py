# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Drone assignment between formations and smooth, staggered flight paths."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List

import numpy as np

from .formations import Formation
from .mathutil import smootherstep
from .timeline import Timeline

LEAF = 8


def match(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    """Approximate minimum-travel assignment between two equal-size point clouds.

    Recursive coordinate bisection on *normalised* clouds (each centred and scaled to unit
    extent, so a small sphere maps sensibly onto a large portrait). Returns ``perm`` such that
    drone ``i`` at ``A[i]`` should fly to ``B[perm[i]]``. O(N log N).
    """
    n = len(A)
    if n != len(B):
        raise ValueError("match() needs equal-size point sets")
    if n == 0:
        return np.zeros(0, int)

    def norm(P):
        P = P.astype(np.float64)
        c = (P.max(0) + P.min(0)) / 2
        s = max(float(np.ptp(P, axis=0).max()), 1e-9)
        return (P - c) / s

    a, b = norm(A), norm(B)
    perm = np.empty(n, int)
    stack = [(np.arange(n), np.arange(n))]
    while stack:
        ia, ib = stack.pop()
        m = len(ia)
        ext = np.ptp(a[ia], axis=0) + np.ptp(b[ib], axis=0)
        ax = int(np.argmax(ext))
        if m <= LEAF:
            perm[ia[np.argsort(a[ia, ax])]] = ib[np.argsort(b[ib, ax])]
            continue
        h = m // 2
        oa = np.argpartition(a[ia, ax], h)
        ob = np.argpartition(b[ib, ax], h)
        stack.append((ia[oa[:h]], ib[ob[:h]]))
        stack.append((ia[oa[h:]], ib[ob[h:]]))
    return perm


@dataclass
class DroneState:
    pos: np.ndarray      # (n,3)
    col: np.ndarray      # (n,3)
    bri: np.ndarray      # (n,)
    energy: np.ndarray   # (n,) 0..1 - "transforming" glow
    phase: str = ""


class Choreographer:
    def __init__(self, formations: List[Formation], timeline: Timeline, rng: np.random.Generator):
        if len(formations) != len(timeline.segments):
            raise ValueError("one formation instance per segment required")
        self.f = formations
        self.tl = timeline
        self.n = formations[0].n if formations else 0
        n = self.n
        self.delay = []
        self.arc1 = []
        self.arc2 = []
        self.span = []
        for k, seg in enumerate(timeline.segments):
            if k > 0 and formations[k] is not formations[k - 1]:
                A = formations[k - 1].positions(seg.start)
                B = formations[k].positions(seg.start)
                formations[k].permute(match(A, B))
            A = formations[k - 1].positions(seg.start).copy() if k else formations[0].positions(0).copy()
            B = formations[k].positions(seg.start + seg.transition).copy()
            self.delay.append(self._delays(seg.style, A, B, rng))
            sc = {"launch": 0.03, "swirl": 0.10, "burst": 0.16, "cascade": 0.10, "morph": 0.08}[seg.style]
            self.arc1.append((rng.normal(size=(n, 3)) * sc).astype(np.float32))
            self.arc2.append((rng.normal(size=(n, 3)) * sc * 0.6).astype(np.float32))
            self.span.append(0.7 if seg.style == "launch" else 0.55)
        self._energy0 = np.zeros(n, np.float32)

    @staticmethod
    def _delays(style, A, B, rng):
        n = len(A)
        if n == 0:
            return np.zeros(0, np.float32)
        r = rng.random(n)

        def nrm(v):
            return (v - v.min()) / max(float(np.ptp(v)), 1e-6)

        if style == "cascade":       # top of the target forms first
            d = 0.72 * nrm(-B[:, 1]) + 0.28 * r
        elif style == "burst":       # centre first, rippling outwards
            d = 0.65 * nrm(np.hypot(B[:, 0], B[:, 1] - 0.03)) + 0.35 * r
        elif style == "swirl":       # inner ring first
            d = 0.6 * nrm(np.hypot(A[:, 0], A[:, 2])) + 0.4 * r
        elif style == "launch":      # rows lift off in waves from the centre outwards
            d = 0.55 * nrm(np.abs(A[:, 0])) + 0.45 * r
        else:
            d = r
        return d.astype(np.float32)

    def _controls(self, k, A, B):
        """Absolute Bezier control points for transition k."""
        style = self.tl.segments[k].style
        if style == "launch":
            lift = np.maximum(B[:, 1] - A[:, 1], 0.2)[:, None]
            c1 = A + np.array([0, 1, 0], np.float32) * (0.85 * lift) + self.arc1[k]
            c2 = B - np.array([0, 1, 0], np.float32) * 0.12 + self.arc2[k]
        elif style == "swirl":
            tA = np.stack([-A[:, 2], np.zeros(len(A)), A[:, 0]], 1)
            tB = np.stack([-B[:, 2], np.zeros(len(B)), B[:, 0]], 1)
            c1 = A + 0.9 * tA + self.arc1[k]
            c2 = B + 0.6 * tB + self.arc2[k]
        elif style == "burst":
            out = A - A.mean(0)
            c1 = A + 0.7 * out + self.arc1[k]
            c2 = B + np.array([0, 0, -0.25], np.float32) + self.arc2[k]
        elif style == "cascade":
            c1 = A + np.array([0, 0.12, -0.1], np.float32) + self.arc1[k]
            c2 = B + np.array([0, 0.18, -0.12], np.float32) + self.arc2[k]
        else:
            c1 = A + self.arc1[k]
            c2 = B + self.arc2[k]
        return c1, c2

    def state(self, t: float) -> DroneState:
        ph = self.tl.phase_at(t)
        k = ph.index
        F = self.f[k]
        if not ph.transitioning or F is self.f[k - 1]:
            pos = F.positions(t)
            col = F.colors(t)
            return DroneState(pos, col, F.brightness(t), self._energy0, ph.name)
        P = self.f[k - 1]
        A = P.positions(t).copy()
        cA = P.colors(t)
        bA = P.brightness(t)
        B = F.positions(t)
        cB = F.colors(t)
        bB = F.brightness(t)
        span = self.span[k]
        e = smootherstep((ph.progress - self.delay[k] * span) / (1 - span)).astype(np.float32)
        c1, c2 = self._controls(k, A, B)
        ee = e[:, None]
        u = 1 - ee
        pos = (u * u * u) * A + (3 * u * u * ee) * c1 + (3 * u * ee * ee) * c2 + (ee * ee * ee) * B
        col = cA + (cB - cA) * ee
        energy = np.sin(math.pi * e).astype(np.float32)
        bri = bA + (bB - bA) * e
        if self.tl.segments[k].style != "launch":
            bri = bri * (1 + 0.25 * energy) + 0.08 * energy * np.maximum(bA, bB)
        return DroneState(pos.astype(np.float32), col.astype(np.float32), bri.astype(np.float32), energy,
                          ph.name)
