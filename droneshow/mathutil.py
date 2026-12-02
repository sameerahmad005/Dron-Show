# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Small vectorised math helpers shared by the engine."""
from __future__ import annotations

import math

import numpy as np


def smootherstep(x):
    """Quintic ease (C2 continuous). Works on scalars and arrays."""
    x = np.clip(x, 0.0, 1.0)
    return x * x * x * (x * (x * 6 - 15) + 10)


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def sstep(x: float) -> float:
    """Scalar quintic ease (avoids numpy overhead in per-frame scalar code)."""
    x = 0.0 if x < 0 else 1.0 if x > 1 else x
    return x * x * x * (x * (x * 6 - 15) + 10)


def ease_out_cubic(x):
    x = np.clip(x, 0.0, 1.0)
    return 1 - (1 - x) ** 3


def bezier3(p0, c1, c2, p1, e):
    """Cubic Bezier through p0 -> p1 with absolute control points; ``e`` is (N,) or scalar."""
    e = np.asarray(e, dtype=np.float32)
    if e.ndim == 1:
        e = e[:, None]
    u = 1.0 - e
    return (u * u * u) * p0 + (3 * u * u * e) * c1 + (3 * u * e * e) * c2 + (e * e * e) * p1


def rot_y(p, a, out=None):
    c, s = math.cos(a), math.sin(a)
    x, z = p[:, 0], p[:, 2]
    if out is None:
        out = np.empty_like(p)
    nx = x * c + z * s
    nz = -x * s + z * c
    out[:, 1] = p[:, 1]
    out[:, 0] = nx
    out[:, 2] = nz
    return out


def rot_x(p, a, out=None):
    c, s = math.cos(a), math.sin(a)
    y, z = p[:, 1], p[:, 2]
    if out is None:
        out = np.empty_like(p)
    ny = y * c - z * s
    nz = y * s + z * c
    out[:, 0] = p[:, 0]
    out[:, 1] = ny
    out[:, 2] = nz
    return out


def rot_z(p, a, out=None):
    c, s = math.cos(a), math.sin(a)
    x, y = p[:, 0], p[:, 1]
    if out is None:
        out = np.empty_like(p)
    nx = x * c - y * s
    ny = x * s + y * c
    out[:, 2] = p[:, 2]
    out[:, 0] = nx
    out[:, 1] = ny
    return out


def fibonacci_sphere(n: int) -> np.ndarray:
    if n <= 0:
        return np.zeros((0, 3), np.float32)
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    th = math.pi * (1 + 5 ** 0.5) * i
    return np.stack([np.sin(phi) * np.cos(th), np.cos(phi), np.sin(phi) * np.sin(th)], 1).astype(np.float32)


def hsv_to_rgb(h, s, v):
    """Vectorised HSV -> RGB (all inputs broadcastable arrays in 0..1)."""
    h = np.asarray(h, np.float32) % 1.0
    s = np.broadcast_to(np.asarray(s, np.float32), h.shape)
    v = np.broadcast_to(np.asarray(v, np.float32), h.shape)
    i = np.floor(h * 6).astype(int) % 6
    f = h * 6 - np.floor(h * 6)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    r = np.choose(i, [v, q, p, p, t, v])
    g = np.choose(i, [t, v, v, q, p, p])
    b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], -1).astype(np.float32)


def hash01(i, salt: float = 0.0):
    """Deterministic per-index pseudo random in [0,1) (stateless; safe for seeking)."""
    x = np.sin(np.asarray(i, np.float64) * 12.9898 + salt * 78.233) * 43758.5453
    return (x - np.floor(x)).astype(np.float32)


def hex_lattice(w: float, h: float, s: float):
    """Hexagonal lattice covering a w x h pixel box with spacing s. Returns X, Y, col idx, row idx."""
    s = max(float(s), 1e-3)
    dy = s * 0.8660254
    nj, ni = int(h / dy) + 1, int(w / s) + 2
    jj, ii = np.meshgrid(np.arange(nj), np.arange(ni), indexing="ij")
    X = ii * s + (jj % 2) * s * 0.5
    Y = jj * dy
    ok = (X < w - 1) & (Y < h - 1)
    return X[ok], Y[ok], ii[ok], jj[ok]


BAYER4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16.0


def fit_count(points: np.ndarray, n: int, rng: np.random.Generator, hidden_ref: np.ndarray | None = None):
    """Make exactly ``n`` drone slots from a point cloud.

    Returns (positions (n,3), visible (n,) bool, source index (n,) into ``points`` or -1).
    Surplus points are subsampled evenly; missing slots become *hidden* drones (lights off)
    parked just behind randomly chosen visible points so they travel with the formation.
    """
    m = len(points)
    if n <= 0:
        return np.zeros((0, 3), np.float32), np.zeros(0, bool), np.zeros(0, int)
    if m >= n:
        idx = np.sort(rng.choice(m, n, replace=False)) if m > n else np.arange(n)
        return points[idx].astype(np.float32), np.ones(n, bool), idx
    if m == 0:
        ref = hidden_ref if hidden_ref is not None and len(hidden_ref) else np.zeros((1, 3), np.float32)
        pick = rng.integers(0, len(ref), n)
        pos = ref[pick] + np.array([0, 0, 0.15], np.float32)
        return pos.astype(np.float32), np.zeros(n, bool), np.full(n, -1)
    extra = n - m
    pick = rng.integers(0, m, extra)
    hid = points[pick] + np.array([0.0, 0.0, 0.12], np.float32) + rng.normal(0, 0.01, (extra, 3))
    pos = np.concatenate([points, hid]).astype(np.float32)
    vis = np.concatenate([np.ones(m, bool), np.zeros(extra, bool)])
    src = np.concatenate([np.arange(m), np.full(extra, -1)])
    return pos, vis, src
