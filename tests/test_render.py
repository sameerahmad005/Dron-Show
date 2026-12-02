# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Rendering smoke, regression, memory and performance tests."""
import os
import time
import tracemalloc

import numpy as np
import pytest

from droneshow.errors import ConfigError
from droneshow.live import AdaptiveQuality, PlaybackClock
from droneshow.show import Show


def test_every_phase_renders(small_cfg):
    show = Show(small_cfg(text="HI", formations=["heart", "star", "helix", "double_sphere", "wave", "spiral", "logo",
                                                 "text"]), 180, 320)
    lit = {}
    for t in np.arange(0, show.duration, 0.5):
        f = show.frame(float(t))
        assert f.shape == (320, 180, 4) and f.dtype == np.uint8
        lit[show.phase(float(t))] = max(lit.get(show.phase(float(t)), 0), int(f[..., :3].max()))
    assert len(lit) >= 15
    for name in ("vortex", "sphere", "heart", "helix", "reveal"):
        assert lit[name] > 120, f"{name} looks empty"


@pytest.mark.parametrize("n", [0, 1, 3, 25])
def test_zero_and_low_drone_counts_render(small_cfg, n):
    show = Show(small_cfg(drones=n), 180, 320)
    for t in (0.5, 5.0, 13.0, 21.0, 27.0, 32.5):
        f = show.frame(t)
        assert np.isfinite(f).all()


def test_show_without_portrait(small_cfg, tmp_path):
    from droneshow.timeline import Segment, Timeline
    tl = Timeline([Segment("ground", 0), Segment("vortex", 2, 2, "launch"), Segment("star", 6, 2)], 10.0).validate()
    show = Show(small_cfg(photo=None), 180, 320, tl)
    assert show.portrait is None and show.photo_path is None
    show.frame(7.0)


def test_custom_formation_requires_file(small_cfg):
    with pytest.raises(ConfigError):
        small_cfg(formations=["custom"])


def test_frames_are_deterministic(small_cfg):
    a = Show(small_cfg(), 180, 320)
    b = Show(small_cfg(), 180, 320)
    for t in (4.0, 4.1, 26.0):
        assert np.array_equal(a.frame(t), b.frame(t))


def test_restart_clears_trails_and_is_repeatable(small_cfg):
    show = Show(small_cfg(), 180, 320)
    first = [show.frame(k / 10).copy() for k in range(0, 60, 3)]
    show.reset()
    assert show.renderer.trail_np.max() == 0
    second = [show.frame(k / 10).copy() for k in range(0, 60, 3)]
    for x, y in zip(first, second):
        assert np.array_equal(x, y)


def test_pause_renders_still_frame(small_cfg):
    show = Show(small_cfg(), 180, 320)
    for _ in range(12):  # paused: same t every frame -> converges to an identical image
        f = show.frame(17.0).copy()
    assert np.array_equal(f, show.frame(17.0))


def test_fade_in_and_out(small_cfg):
    show = Show(small_cfg(), 180, 320)
    assert show.frame(0.0)[..., :3].max() == 0
    assert show.frame(show.duration - 1e-4)[..., :3].max() <= 2


def test_playback_clock():
    now = [100.0]
    c = PlaybackClock(lambda: now[0])
    now[0] += 2
    assert c.now() == pytest.approx(2)
    c.pause()
    now[0] += 5
    assert c.now() == pytest.approx(2) and c.paused
    c.resume()
    now[0] += 1
    assert c.now() == pytest.approx(3)
    c.restart()
    assert c.now() == 0
    c.seek(10)
    assert c.now() == pytest.approx(10)
    assert c.toggle() is True and c.toggle() is False


def test_adaptive_quality_steps(small_cfg):
    aq = AdaptiveQuality(target_fps=60, window=3)
    for _ in range(3):
        r = aq.update(0.05)
    assert r == 1
    for _ in range(3):
        r = aq.update(0.001)
    assert r == 0
    show = Show(small_cfg(quality="ultra"), 180, 320)
    AdaptiveQuality.apply(show.renderer, show.cfg.preset, 3)
    assert show.renderer.taps_n == 1 and show.renderer.bloom_levels <= 1
    show.frame(10.0)


def test_memory_is_stable(small_cfg):
    """No per-frame leaks: steady-state rendering must not grow Python-tracked memory."""
    show = Show(small_cfg(), 270, 480)
    for k in range(20):
        show.frame(15 + k / 10)
    tracemalloc.start()
    base = tracemalloc.take_snapshot()
    for k in range(120):
        show.frame(17 + k / 30)
    grown = sum(s.size_diff for s in tracemalloc.take_snapshot().compare_to(base, "filename"))
    tracemalloc.stop()
    assert grown < 2_000_000, f"memory grew by {grown} bytes over 120 frames"


@pytest.mark.perf
def test_render_performance(small_cfg):
    """540x960 / 3000 drones must render comfortably faster than real time on a CPU."""
    show = Show(small_cfg(drones=3000, quality="medium"), 540, 960)
    show.frame(16.0)
    t0 = time.perf_counter()
    for k in range(30):
        show.frame(16 + k / 30)
    ms = (time.perf_counter() - t0) / 30 * 1000
    limit = float(os.environ.get("DRONESHOW_PERF_MS", "120"))
    assert ms < limit, f"{ms:.1f} ms/frame"
