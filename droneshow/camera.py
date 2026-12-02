# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Cinematic camera: eased key-frame interpolation + perspective projection."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from .mathutil import sstep
from .timeline import CameraKey

BASE_DIST = 2.3   # distance at which world scale == 1 (U pixels per unit)


@dataclass
class CameraPose:
    yaw: float = 0.0
    pitch: float = 0.0
    roll: float = 0.0
    dist: float = BASE_DIST
    target_y: float = 0.0


class Camera:
    def __init__(self, keys: List[CameraKey], handheld: float = 1.0):
        self.keys = sorted(keys, key=lambda k: k.t) or [CameraKey(0.0)]
        self.handheld = handheld

    def pose(self, t: float) -> CameraPose:
        ks = self.keys
        if t <= ks[0].t:
            a = b = ks[0]
            u = 0.0
        elif t >= ks[-1].t:
            a = b = ks[-1]
            u = 0.0
        else:
            i = 0
            while i + 1 < len(ks) and ks[i + 1].t <= t:
                i += 1
            a, b = ks[i], ks[i + 1]
            u = sstep((t - a.t) / max(b.t - a.t, 1e-6))
        lerp = lambda x, y: x + (y - x) * u  # noqa: E731
        h = self.handheld
        return CameraPose(
            yaw=lerp(a.yaw, b.yaw) + h * 0.012 * math.sin(0.37 * t) + h * 0.006 * math.sin(0.91 * t + 1.3),
            pitch=lerp(a.pitch, b.pitch) + h * 0.008 * math.sin(0.53 * t + 0.7),
            roll=lerp(a.roll, b.roll) + h * 0.004 * math.sin(0.29 * t + 2.1),
            dist=lerp(a.dist, b.dist),
            target_y=lerp(a.target_y, b.target_y),
        )


class Projector:
    """World (N,3) -> screen pixels + depth scale with preallocated scratch buffers."""

    def __init__(self, width: int, height: int, unit: float):
        self.W, self.H, self.U = width, height, unit
        self._cap = 0
        self._ensure(1024)

    def _ensure(self, n):
        if n > self._cap:
            self._cap = max(n, int(self._cap * 1.5))
            c = self._cap
            self.x = np.empty(c, np.float32)
            self.y = np.empty(c, np.float32)
            self.z = np.empty(c, np.float32)
            self.t = np.empty(c, np.float32)
            self.k = np.empty(c, np.float32)

    def project(self, P: np.ndarray, pose: CameraPose, out_sx: Optional[np.ndarray] = None,
                out_sy: Optional[np.ndarray] = None):
        """Returns (sx, sy, k, zc) views valid until the next call. k = perspective scale."""
        n = len(P)
        self._ensure(n)
        x, y, z, tmp, k = self.x[:n], self.y[:n], self.z[:n], self.t[:n], self.k[:n]
        cy, sy_ = math.cos(pose.yaw), math.sin(pose.yaw)
        cp, sp = math.cos(pose.pitch), math.sin(pose.pitch)
        cr, sr = math.cos(pose.roll), math.sin(pose.roll)
        px, py, pz = P[:, 0], P[:, 1], P[:, 2]
        # yaw (around y)
        np.multiply(px, cy, out=x)
        x += pz * sy_
        np.multiply(pz, cy, out=z)
        z -= px * sy_
        # translate to look-at height, then pitch (around x)
        np.subtract(py, pose.target_y, out=tmp)
        np.multiply(tmp, cp, out=y)
        y -= z * sp
        np.multiply(tmp, sp, out=tmp)
        z *= cp
        z += tmp
        # roll
        if pose.roll:
            np.multiply(x, cr, out=tmp)
            tmp -= y * sr
            y *= cr
            y += x * sr
            x[:] = tmp
        # perspective
        np.add(z, pose.dist, out=tmp)
        np.maximum(tmp, 0.05, out=tmp)
        np.divide(BASE_DIST, tmp, out=k)
        sx = out_sx if out_sx is not None else np.empty(n, np.float32)
        sy = out_sy if out_sy is not None else np.empty(n, np.float32)
        np.multiply(x, k, out=sx)
        sx *= self.U
        sx += self.W * 0.5
        np.multiply(y, k, out=sy)
        sy *= -self.U
        sy += self.H * 0.47
        return sx, sy, k, tmp
