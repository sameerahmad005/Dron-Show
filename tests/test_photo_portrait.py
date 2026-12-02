# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
import os
import time

import numpy as np
import pytest
from PIL import Image

from droneshow import photo
from droneshow.config import COLOR_PROFILES
from droneshow.errors import PhotoError
from droneshow.photo import discover_photo, load_image, preprocess, subject_mask, PreprocessOptions
from droneshow.portrait import PortraitOptions, build_portrait

from .conftest import draw_face


# ---------------------------------------------------------------- discovery
def test_explicit_photo_selection(face_path):
    assert str(discover_photo(face_path)) == face_path


def test_explicit_missing_photo(tmp_path):
    with pytest.raises(PhotoError, match="not found"):
        discover_photo(str(tmp_path / "nope.jpg"))


def test_explicit_unsupported_extension(tmp_path):
    p = tmp_path / "a.gif"
    Image.new("RGB", (32, 32)).save(p)
    with pytest.raises(PhotoError, match="Unsupported"):
        discover_photo(str(p))


def test_discovery_newest_and_skips(tmp_path):
    old, new = tmp_path / "old.jpg", tmp_path / "new.webp"
    Image.new("RGB", (32, 32)).save(old)
    Image.new("RGB", (32, 32)).save(new)
    os.utime(old, (time.time() - 100, time.time() - 100))
    shot = tmp_path / "screenshot_00.png"
    Image.new("RGB", (32, 32)).save(shot)
    os.utime(shot, (time.time() + 100, time.time() + 100))
    assert discover_photo(None, [str(tmp_path)]).name == "new.webp"


def test_discovery_none_found(tmp_path):
    (tmp_path / "notes.txt").write_text("x")
    with pytest.raises(PhotoError, match="No photo found"):
        discover_photo(None, [str(tmp_path), str(tmp_path / "missing")])


@pytest.mark.parametrize("ext,fmt", [(".jpg", "JPEG"), (".jpeg", "JPEG"), (".png", "PNG"), (".webp", "WEBP"), (".bmp", "BMP")])
def test_supported_formats_load(tmp_path, ext, fmt):
    p = tmp_path / f"f{ext}"
    draw_face(120, 160).save(p, fmt)
    im = load_image(p)
    assert im.size == (120, 160) and im.mode == "RGB"


# ---------------------------------------------------------------- invalid images
def test_invalid_image_text_file(tmp_path):
    p = tmp_path / "fake.jpg"
    p.write_text("definitely not a jpeg")
    with pytest.raises(PhotoError, match="not a valid image"):
        load_image(p)


def test_truncated_image(tmp_path):
    p = tmp_path / "cut.png"
    draw_face().save(p)
    data = p.read_bytes()
    p.write_bytes(data[: len(data) // 3])
    with pytest.raises(PhotoError):
        load_image(p)


def test_too_small_image(tmp_path):
    p = tmp_path / "tiny.png"
    Image.new("RGB", (8, 8)).save(p)
    with pytest.raises(PhotoError, match="too small"):
        load_image(p)


def test_gif_content_rejected(tmp_path):
    p = tmp_path / "anim.png"  # wrong extension, real GIF content
    Image.new("RGB", (64, 64)).save(p, "GIF")
    with pytest.raises(PhotoError, match="Unsupported image format"):
        load_image(p)


# ---------------------------------------------------------------- preprocessing / background
def test_preprocess_rotate_and_downscale():
    im = draw_face(1200, 600)
    out = preprocess(im, PreprocessOptions(rotate=90, max_side=500))
    assert max(out.size) == 500 and out.size[1] > out.size[0]


def test_auto_background_finds_subject():
    m = subject_mask(draw_face(), "auto")
    assert m.method == "auto" and m.mask is not None
    a = np.asarray(m.mask) > 127
    assert a[400, 300] and not a[20, 20]


def test_ai_background_fallback(monkeypatch):
    def boom(_):
        raise ImportError("no rembg")
    monkeypatch.setattr(photo, "_ai_mask", boom)
    m = subject_mask(draw_face(), "ai")
    assert m.method == "auto" and "unavailable" in m.note


def test_ai_background_runtime_failure(monkeypatch):
    monkeypatch.setattr(photo, "_ai_mask", lambda im: (_ for _ in ()).throw(RuntimeError("model download failed")))
    m = subject_mask(draw_face(), "ai")
    assert m.method == "auto" and "failed" in m.note


def test_keep_and_alpha_modes():
    assert subject_mask(draw_face(), "keep").mask is None
    rgba = draw_face().convert("RGBA")
    a = Image.new("L", rgba.size, 0)
    a.paste(255, (150, 150, 450, 800))
    rgba.putalpha(a)
    assert subject_mask(rgba, "keep").method == "alpha"


def test_busy_background_falls_back_to_whole_photo():
    rng = np.random.default_rng(1)
    noise = Image.fromarray(rng.integers(0, 255, (300, 300, 3), dtype=np.uint8))
    m = subject_mask(noise, "auto")
    assert m.method in ("auto", "none")


# ---------------------------------------------------------------- portrait
def test_portrait_counts_and_fit():
    ps = build_portrait(draw_face(), 2000, PortraitOptions(), area=(0.9, 1.18))
    assert 0 < len(ps) <= 2000
    assert np.isfinite(ps.pos).all()
    assert np.ptp(ps.pos[:, 0]) <= 0.9 + 1e-6 and np.ptp(ps.pos[:, 1]) <= 1.18 + 1e-6
    assert ps.col.shape == (len(ps), 3) and ps.bri.shape == (len(ps),)
    assert ps.meta["outline"] > 0


@pytest.mark.parametrize("n", [0, 1, 5, 50])
def test_portrait_zero_and_low_counts(n):
    ps = build_portrait(draw_face(), n, PortraitOptions())
    assert len(ps) <= n
    if n >= 5:
        assert len(ps) > 0


def test_accuracy_guard_caps_density():
    small = draw_face(60, 80)
    ps = build_portrait(small, 200000, PortraitOptions())
    assert ps.meta["capped"] and len(ps) < 200000


@pytest.mark.parametrize("profile", COLOR_PROFILES)
def test_color_profiles(profile):
    ps = build_portrait(draw_face(), 300, PortraitOptions(color=profile))
    assert ps.col.min() >= 0 and ps.col.max() <= 1.0001


@pytest.mark.parametrize("size", [(900, 500), (400, 900)])
def test_orientations_fit_area(size):
    ps = build_portrait(draw_face(*size), 800, PortraitOptions(), area=(0.8, 1.0))
    assert np.ptp(ps.pos[:, 0]) <= 0.8 + 1e-6 and np.ptp(ps.pos[:, 1]) <= 1.0 + 1e-6


def _density_at(ps, u, v, r_px):
    """Drones within r_px (photo pixels) of photo point (u, v), via the portrait's image->world map."""
    m = ps.meta
    ox, oy = m["origin"]
    wx, wy = (u - ox) * m["scale"], -(v - oy) * m["scale"] + 0.03
    d = np.hypot(ps.pos[:, 0] - wx, ps.pos[:, 1] - wy)
    return int((d < r_px * m["scale"]).sum())


@pytest.mark.parametrize("bg", ["keep", "auto"])
def test_facial_features_are_darker_than_skin(bg):
    """Eyes and mouth must stay visible: fewer drones there than on the cheeks."""
    ps = build_portrait(draw_face(), 4000, PortraitOptions(bg=bg, detail=0.0))
    eye_l, eye_r = _density_at(ps, 260, 275, 12), _density_at(ps, 340, 275, 12)
    mouth = _density_at(ps, 300, 375, 12)
    cheek_l, cheek_r = _density_at(ps, 225, 340, 12), _density_at(ps, 375, 340, 12)
    skin = (cheek_l + cheek_r) / 2
    assert skin > 5
    assert eye_l < 0.5 * skin and eye_r < 0.5 * skin and mouth < skin


def test_dark_clothing_is_sparser_than_face():
    """Drone density follows tone: a dark shirt gets far fewer drones than the face."""
    im = draw_face(bg=(235, 235, 235))
    from PIL import ImageDraw
    ImageDraw.Draw(im).rectangle((150, 470, 450, 800), fill=(25, 25, 30))
    ps = build_portrait(im, 4000, PortraitOptions())
    face = _density_at(ps, 300, 330, 25)
    shirt = _density_at(ps, 300, 600, 25)
    assert shirt < 0.4 * face


def test_feature_detail_adds_drones_on_edges():
    plain = build_portrait(draw_face(), 3000, PortraitOptions(detail=0.0))
    detailed = build_portrait(draw_face(), 3000, PortraitOptions(detail=1.0))
    # the eye rim (edge of the dark eye on light skin) gains drones with detail on
    rim = lambda ps: _density_at(ps, 240, 275, 6) + _density_at(ps, 280, 275, 6)  # noqa: E731
    assert rim(detailed) >= rim(plain)


def test_framed_id_photo_background_is_removed():
    """A thin printed frame line must not stop background removal (common for ID photos)."""
    from PIL import ImageDraw
    from droneshow.photo import subject_mask
    im = Image.new("RGB", (640, 840), (245, 245, 245))
    face = draw_face(560, 760, bg=(240, 242, 246))
    im.paste(face, (40, 40))
    ImageDraw.Draw(im).rectangle((38, 38, 601, 801), outline=(60, 60, 60), width=2)
    sm = subject_mask(im, "auto")
    assert sm.method == "auto"
    m = np.asarray(sm.mask) > 127
    assert not m[60, 60] and not m[60, 580] and not m[300, 70]     # background inside the frame
    assert m[400, 320]                                                # face


def test_brightness_option_scales():
    a = build_portrait(draw_face(), 500, PortraitOptions(brightness=0.5))
    b = build_portrait(draw_face(), 500, PortraitOptions(brightness=1.5))
    assert b.bri.mean() > a.bri.mean() * 1.8


def test_blank_image_does_not_crash():
    ps = build_portrait(Image.new("RGB", (200, 200), (128, 128, 128)), 300, PortraitOptions())
    assert len(ps) <= 300 and np.isfinite(ps.pos).all()
