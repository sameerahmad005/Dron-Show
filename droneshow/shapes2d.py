# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Rasterised 2-D sources for formations: text and images (logos / silhouettes)."""
from __future__ import annotations

import os
import sys
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .mathutil import hex_lattice

_FONT_CANDIDATES = [
    "DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "Helvetica.ttc", "segoeuib.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]
if sys.platform == "win32":
    _FONT_CANDIDATES.insert(0, os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arialbd.ttf"))

_font_cache = {}


def load_font(size: int = 200):
    if size in _font_cache:
        return _font_cache[size]
    font = None
    for f in _FONT_CANDIDATES:
        try:
            font = ImageFont.truetype(f, size)
            break
        except Exception:
            continue
    if font is None:
        try:
            font = ImageFont.load_default(size=size)  # Pillow >= 10.1 ships a scalable font
        except TypeError:
            font = ImageFont.load_default()
    _font_cache[size] = font
    return font


def text_mask(text: str) -> Optional[Image.Image]:
    font = load_font(200)
    lines = text.split("\n")[:3]
    img = Image.new("L", (3600, 300 * len(lines) + 80), 0)
    d = ImageDraw.Draw(img)
    for k, line in enumerate(lines):
        d.text((20, 20 + k * 260), line, fill=255, font=font)
    bb = img.getbbox()
    return img.crop(bb) if bb else None


def mask_points(mask: Image.Image, spacing_world: float, max_w: float, max_h: float,
                center=(0.0, 0.0), z: float = -0.02, threshold: int = 127) -> np.ndarray:
    """Sample a hex lattice inside a binary mask, fitted into max_w x max_h world units."""
    w, h = mask.size
    if w < 2 or h < 2 or spacing_world <= 0:
        return np.zeros((0, 3), np.float32)
    sc = min(max_h / h, max_w / w)
    X, Y, _, _ = hex_lattice(w, h, spacing_world / sc)
    a = np.asarray(mask)
    ok = a[Y.astype(int), X.astype(int)] > threshold
    X, Y = X[ok], Y[ok]
    x = (X - w / 2) * sc + center[0]
    y = -(Y - h / 2) * sc + center[1]
    return np.stack([x, y, np.full_like(x, z)], 1).astype(np.float32)


def text_points(text: str, spacing_world: float, center_y: float = 0.0, max_w: float = 0.86,
                height: float = 0.085) -> np.ndarray:
    if not text or not text.strip():
        return np.zeros((0, 3), np.float32)
    m = text_mask(text.strip())
    if m is None:
        return np.zeros((0, 3), np.float32)
    return mask_points(m, spacing_world, max_w, height, (0.0, center_y))


def image_mask(path_or_image) -> Image.Image:
    """Binary-ish mask from a logo image: alpha if present, else luminance contrast vs. border."""
    im = path_or_image if isinstance(path_or_image, Image.Image) else Image.open(path_or_image)
    im.load()
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        a = im.convert("RGBA").getchannel("A")
        if np.asarray(a).min() < 200:
            return a
    g = np.asarray(im.convert("L")).astype(np.float32)
    border = np.concatenate([g[0], g[-1], g[:, 0], g[:, -1]])
    bgv = float(np.median(border))
    diff = np.abs(g - bgv)
    return Image.fromarray(np.where(diff > 40, 255, 0).astype(np.uint8))


def count_for_spacing(mask: Image.Image, n_target: int, max_w: float, max_h: float) -> float:
    """Find a world spacing that puts roughly ``n_target`` points inside ``mask``."""
    lo, hi = 1e-4, max(max_w, max_h)
    for _ in range(24):
        mid = (lo + hi) / 2
        if len(mask_points(mask, mid, max_w, max_h)) > n_target:
            lo = mid
        else:
            hi = mid
    return hi
