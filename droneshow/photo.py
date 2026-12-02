# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Photo discovery, loading, preprocessing and subject (background) separation."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps, UnidentifiedImageError

from .errors import PhotoError

log = logging.getLogger("droneshow.photo")

SUPPORTED_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
_SKIP_PREFIX = ("drone_show", "screenshot", "preview_", "logo")
MAX_PIXELS = 60_000_000  # refuse decompression bombs early


# ---------------------------------------------------------------------------
# Discovery / loading
# ---------------------------------------------------------------------------
def discover_photo(explicit: Optional[str] = None, folders: Iterable[str] = ()) -> Path:
    """Return the photo to use.

    * ``explicit`` path wins and must exist and have a supported extension.
    * otherwise the newest supported image in ``folders`` (in order) is used.
    """
    if explicit:
        p = Path(explicit)
        if not p.is_file():
            raise PhotoError(f"Photo not found: {explicit}")
        if p.suffix.lower() not in SUPPORTED_EXT:
            raise PhotoError(f"Unsupported photo format {p.suffix!r}. Supported: {', '.join(SUPPORTED_EXT)}")
        return p
    for folder in folders:
        if not folder or not os.path.isdir(folder):
            continue
        cands = [Path(folder) / f for f in os.listdir(folder)
                 if f.lower().endswith(SUPPORTED_EXT) and not f.lower().startswith(_SKIP_PREFIX)
                 and (Path(folder) / f).is_file()]
        if cands:
            return max(cands, key=lambda p: p.stat().st_mtime)
    raise PhotoError("No photo found. Pass --photo PATH or put a .jpg/.jpeg/.png/.webp/.bmp file "
                     "in the current folder.")


def load_image(path) -> Image.Image:
    """Open and fully decode an image. Keeps an alpha channel if present (RGBA), else RGB."""
    try:
        with Image.open(path) as probe:
            fmt = (probe.format or "").upper()
            w, h = probe.size
            probe.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as e:
        raise PhotoError(f"Cannot read image {os.path.basename(str(path))}: not a valid image ({e})") from e
    if fmt not in ("JPEG", "PNG", "WEBP", "BMP", "MPO"):
        raise PhotoError(f"Unsupported image format {fmt or 'unknown'}. Use JPG, PNG, WEBP or BMP.")
    if w * h > MAX_PIXELS:
        raise PhotoError(f"Image is too large ({w}x{h}); maximum is {MAX_PIXELS // 1_000_000} megapixels")
    if w < 16 or h < 16:
        raise PhotoError(f"Image is too small ({w}x{h}); minimum is 16x16")
    try:
        im = Image.open(path)
        im.load()
        im = ImageOps.exif_transpose(im)
    except Exception as e:  # truncated files etc.
        raise PhotoError(f"Cannot decode image {os.path.basename(str(path))}: {e}") from e
    has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
    return im.convert("RGBA" if has_alpha else "RGB")


# ---------------------------------------------------------------------------
# Preprocessing
# ---------------------------------------------------------------------------
@dataclass
class PreprocessOptions:
    rotate: int = 0
    max_side: int = 900
    denoise: bool = True


def preprocess(im: Image.Image, opts: PreprocessOptions = PreprocessOptions()) -> Image.Image:
    """Rotate, downscale to a working resolution and lightly denoise (keeps alpha)."""
    if opts.rotate:
        im = im.rotate(-opts.rotate, expand=True)
    im = im.copy()
    im.thumbnail((opts.max_side, opts.max_side), Image.LANCZOS)
    if opts.denoise:
        if im.mode == "RGBA":
            rgb, a = im.convert("RGB"), im.getchannel("A")
            rgb = rgb.filter(ImageFilter.MedianFilter(3))
            im = Image.merge("RGBA", (*rgb.split(), a))
        else:
            im = im.filter(ImageFilter.MedianFilter(3))
    return im


# ---------------------------------------------------------------------------
# Subject separation
# ---------------------------------------------------------------------------
def _flood_background(im: Image.Image) -> Image.Image:
    """Background = pixels close to the border colour that connect to the image edge.

    The connectivity test runs on a slightly dilated copy of the background-coloured pixels, so
    thin lines (a printed frame around an ID photo, a scanner edge) do not cut the background
    in two. Returns an 'L' mask, 255 = subject.
    """
    small = im.convert("RGB").copy()
    small.thumbnail((320, 320))
    small = small.filter(ImageFilter.GaussianBlur(1.5))
    w, h = small.size
    arr = np.asarray(small).astype(np.float32)
    k = max(2, int(0.04 * min(w, h)))
    rings = [np.concatenate([arr[d], arr[-1 - d], arr[:, d], arr[:, -1 - d]]) for d in (0, k)]
    dist = None
    for ring in rings:
        ref = np.median(ring, 0)
        spread = float(np.median(np.abs(ring - ref).sum(1)))
        thresh = float(np.clip(30 + spread * 1.2, 34, 80))
        d = np.abs(arr - ref).sum(-1) / thresh
        dist = d if dist is None else np.minimum(dist, d)
    cand = dist < 1.0
    bridged = Image.fromarray((cand * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7))
    ba = np.asarray(bridged)
    edge = [(x, 0) for x in range(w)] + [(x, h - 1) for x in range(w)] +            [(0, y) for y in range(h)] + [(w - 1, y) for y in range(h)]
    work = bridged.copy()
    for (x, y) in edge:
        if ba[y, x] == 255 and work.getpixel((x, y)) == 255:
            ImageDraw.floodfill(work, (x, y), 128)
    bg = (np.asarray(work) == 128) & cand
    # frame lines are not background-coloured but sit inside the connected background
    bg |= (np.asarray(work) == 128) & (dist < 2.2) & ~np.asarray(
        Image.fromarray((~cand * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(7)), bool)
    m = Image.fromarray(((~bg) * 255).astype(np.uint8))
    m = m.filter(ImageFilter.MedianFilter(5))
    m = m.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.MinFilter(7))   # close holes
    m = m.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))   # remove specks / thin lines
    return _main_components(m)


def _main_components(mask: Image.Image) -> Image.Image:
    """Keep the connected blob nearest the centre plus any other large blobs (>12% of foreground)."""
    m = mask.point(lambda v: 255 if v > 127 else 0)
    a = np.asarray(m)
    total = int((a > 0).sum())
    if total == 0:
        return m
    work = m.copy()
    h, w = a.shape
    yy, xx = np.nonzero(a)
    d = (xx - w / 2) ** 2 + (yy - h * 0.45) ** 2
    order = np.argsort(d)
    keep = np.zeros_like(a, dtype=bool)
    first = True
    for _ in range(24):  # bounded number of components examined
        cur = np.asarray(work)
        rem = np.nonzero(cur[yy[order], xx[order]] == 255)[0]
        if not len(rem):
            break
        k = order[rem[0]]
        ImageDraw.floodfill(work, (int(xx[k]), int(yy[k])), 100)
        comp = np.asarray(work) == 100
        area = int(comp.sum())
        if first or area > 0.12 * total:
            keep |= comp
        first = False
        ImageDraw.floodfill(work, (int(xx[k]), int(yy[k])), 50)
    return Image.fromarray((keep * 255).astype(np.uint8))


def _ai_mask(im: Image.Image) -> Image.Image:
    from rembg import remove  # optional dependency: pip install rembg
    cut = remove(im.convert("RGB"))
    return cut.getchannel("A")


@dataclass
class SubjectMask:
    mask: Optional[Image.Image]   # 'L' at image size, 255 = subject; None = whole photo
    method: str                   # "alpha" | "ai" | "auto" | "none"
    note: str = ""


def subject_mask(im: Image.Image, mode: str = "auto") -> SubjectMask:
    """Separate the main subject from the background with graceful fallbacks.

    ``ai`` -> rembg if installed, else falls back to ``auto`` (with a note).
    Photos with transparency always use their alpha channel.
    """
    if im.mode == "RGBA":
        a = im.getchannel("A")
        frac = (np.asarray(a) > 127).mean()
        if 0.02 < frac < 0.995:
            return SubjectMask(a, "alpha")
    if mode == "keep":
        return SubjectMask(None, "none")
    note = ""
    if mode == "ai":
        try:
            m = _ai_mask(im)
            if _plausible(m):
                return SubjectMask(m.resize(im.size, Image.BILINEAR), "ai")
            note = "AI background removal found no clear subject; using automatic mode"
        except ImportError:
            note = "AI background removal unavailable (pip install rembg); using automatic mode"
        except Exception as e:  # model download / runtime problems
            note = f"AI background removal failed ({e}); using automatic mode"
        log.warning(note)
    try:
        m = _flood_background(im).resize(im.size, Image.BILINEAR)
    except Exception as e:
        return SubjectMask(None, "none", f"automatic background removal failed ({e})")
    if _plausible(m):
        return SubjectMask(m, "auto", note)
    return SubjectMask(None, "none", (note + "; " if note else "") + "no clear subject found - using whole photo")


def _plausible(m: Image.Image) -> bool:
    frac = (np.asarray(m) > 127).mean()
    return 0.06 <= frac <= 0.97


# ---------------------------------------------------------------------------
# Face detection (optional OpenCV) used for framing + detail emphasis
# ---------------------------------------------------------------------------
FACE_DETECTOR_NOTE: Optional[str] = None   # why OpenCV detection is unavailable, if installed but unusable


def _face_cascade_path(cv2) -> Optional[str]:
    """Haar cascade shipped with OpenCV 4.x wheels (OpenCV 5 no longer bundles it)."""
    base = getattr(getattr(cv2, "data", None), "haarcascades", "") or ""
    path = os.path.join(base, "haarcascade_frontalface_default.xml")
    return path if os.path.isfile(path) else None


def detect_face(im: Image.Image) -> Optional[Tuple[int, int, int, int]]:
    """Largest frontal face box (x0, y0, x1, y1) using OpenCV if available, else None."""
    global FACE_DETECTOR_NOTE
    try:
        import cv2  # optional
    except ImportError:
        return None
    path = _face_cascade_path(cv2)
    if path is None:
        FACE_DETECTOR_NOTE = (f"OpenCV {cv2.__version__} has no bundled face model; "
                              'run: pip install "opencv-python-headless<5"')
        return None
    try:
        gray = np.asarray(im.convert("L"))
        casc = cv2.CascadeClassifier(path)
        faces = casc.detectMultiScale(gray, 1.1, 5, minSize=(max(24, gray.shape[1] // 12),) * 2)
        if len(faces) == 0:
            return None
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        return int(x), int(y), int(x + w), int(y + h)
    except Exception as e:
        FACE_DETECTOR_NOTE = f"OpenCV face detection failed ({e})"
        return None


def estimate_face_region(mask: Optional[np.ndarray], w: int, h: int) -> Tuple[int, int, int, int]:
    """Heuristic head box when no detector is available: upper-central part of the subject."""
    if mask is not None and mask.any():
        ys, xs = np.nonzero(mask)
        y0, y1 = ys.min(), ys.max()
        top = y0
        # head width: subject width over the first 25% of its height
        band = (ys < y0 + 0.25 * (y1 - y0))
        cx = xs[band].mean() if band.any() else xs.mean()
        hw = max((xs[band].max() - xs[band].min()) / 2 if band.any() else w * 0.2, w * 0.08)
        hh = min(hw * 2.6, (y1 - y0) * 0.6)
        return int(cx - hw), int(top), int(cx + hw), int(top + hh)
    return int(w * 0.28), int(h * 0.12), int(w * 0.72), int(h * 0.62)
