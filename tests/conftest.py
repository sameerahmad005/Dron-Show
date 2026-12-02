# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from droneshow.config import AudioConfig, ShowConfig  # noqa: E402


def draw_face(w=600, h=800, bg=(40, 90, 160)) -> Image.Image:
    """Synthetic head-and-shoulders portrait on a plain background."""
    im = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(im)
    sx, sy = w / 600, h / 800
    S = lambda *b: tuple(int(v * (sx if i % 2 == 0 else sy)) for i, v in enumerate(b))  # noqa: E731
    d.rectangle(S(150, 450, 450, 800), fill=(200, 200, 210))
    d.ellipse(S(180, 150, 420, 450), fill=(230, 190, 160))
    d.pieslice(S(170, 120, 430, 330), 180, 360, fill=(40, 25, 15))
    d.ellipse(S(240, 260, 280, 290), fill=(30, 20, 20))
    d.ellipse(S(320, 260, 360, 290), fill=(30, 20, 20))
    d.ellipse(S(260, 360, 340, 390), fill=(160, 60, 60))
    return im


@pytest.fixture
def face_path(tmp_path):
    p = tmp_path / "me.png"
    draw_face().save(p)
    return str(p)


@pytest.fixture
def small_cfg(face_path):
    def make(**kw):
        base = dict(photo=face_path, drones=600, quality="low", fps=10, width=180, height=320,
                    audio=AudioConfig(enabled=False))
        base.update(kw)
        return ShowConfig(**base).validate()
    return make


@pytest.fixture(scope="session")
def ffmpeg():
    from droneshow.export import find_ffmpeg
    ff = find_ffmpeg()
    if not ff:
        pytest.skip("FFmpeg not available")
    return ff


@pytest.fixture
def rng():
    return np.random.default_rng(0)
