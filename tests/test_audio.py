# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
import numpy as np
import pytest

from droneshow.audio import synth
from droneshow.audio.audio_io import read_audio, write_wav
from droneshow.audio.engine import AudioEngine, Cue, limit_overlaps, plan_cues, preview_cue, soft_limit
from droneshow.audio.live import LiveAudio
from droneshow.config import SOUND_CUES, AudioConfig
from droneshow.errors import AudioError
from droneshow.fireworks import Fireworks
from droneshow.timeline import default_timeline

SR = 22050


@pytest.fixture(scope="module")
def plan():
    tl = default_timeline(caption=True, duration=12.0)
    fw = Fireworks(tl.fireworks, np.random.default_rng(1))
    return tl, plan_cues(tl, fw.events(), applause=True)


def test_cue_sheet_is_synchronised_with_timeline(plan):
    tl, cues = plan
    names = {c.name for c in cues}
    assert {"ambience", "music", "startup", "takeoff", "riser", "wind", "impact", "transform", "sparkle",
            "reveal", "buzz", "applause", "firework_launch", "firework_burst"} <= names
    launch = next(s for s in tl.segments if s.style == "launch")
    assert any(c.name == "takeoff" and c.start == pytest.approx(launch.start) for c in cues)
    sphere = next(s for s in tl.segments if s.formation == "sphere")
    assert any(c.name == "impact" and c.start == pytest.approx(sphere.start + sphere.transition) for c in cues)
    portrait = next(s for s in tl.segments if s.formation == "portrait")
    assert any(c.name == "reveal" and c.start == pytest.approx(portrait.start + portrait.transition) for c in cues)
    full = default_timeline()
    full_cues = plan_cues(full, [])
    beat = 60 / full.bpm
    assert any(c.name == "whoosh" for c in full_cues)
    for c in full_cues:
        if c.name == "whoosh":   # rotation whooshes peak on the beat grid
            peak = c.start + 0.45
            assert abs(peak / beat - round(peak / beat)) < 1e-6


def test_overlap_limiting():
    cues = [Cue("firework_burst", 1.0 + i * 0.01) for i in range(20)] + [Cue("firework_burst", 1.0 + i * 0.2) for i in range(10)]
    kept = [c for c in limit_overlaps(sorted(cues, key=lambda c: c.start)) if c.name == "firework_burst"]
    assert len(kept) < 10
    starts = sorted(c.start for c in kept)
    assert all(b - a >= 0.09 - 1e-9 for a, b in zip(starts, starts[1:]))
    for c in kept:
        assert sum(1 for d in kept if 0 <= c.start - d.start < 1.5) <= 4


def test_stems_exact_length_and_mix(plan):
    tl, cues = plan
    eng = AudioEngine(AudioConfig(sample_rate=SR))
    stems = eng.render_stems(tl, cues, duration=tl.duration)
    n = int(round(tl.duration * SR))
    assert stems["music"].shape == (n, 2) and stems["effects"].shape == (n, 2)
    mix = eng.mix(stems)
    assert mix.shape == (n, 2) and np.isfinite(mix).all()
    assert np.abs(mix).max() <= 0.89 + 1e-6            # limiter never clips
    assert np.sqrt((mix ** 2).mean()) > 0.01            # not silent
    # quiet intro, loud reveal
    intro = mix[: int(1.0 * SR)]
    reveal = mix[int(8.5 * SR): int(10.5 * SR)]
    assert np.abs(reveal).mean() > np.abs(intro).mean() * 2
    # fades: start from silence and end at silence
    assert np.abs(mix[:50]).max() < 0.02 and np.abs(mix[-50:]).max() < 0.05


def test_volumes_and_mute(plan):
    tl, cues = plan
    cfg = AudioConfig(sample_rate=SR, music_volume=0.0, effects_volume=0.0)
    eng = AudioEngine(cfg)
    n = SR * 4
    stems = {"music": np.ones((n, 2), np.float32) * 0.3, "effects": np.ones((n, 2), np.float32) * 0.3}
    assert eng.mix(stems).max() == 0
    eng.cfg.music_volume = 1.0
    eng.cfg.master_volume = 0.5
    m = eng.mix(stems)
    assert m[SR * 2, 0] == pytest.approx(0.15, abs=1e-3)       # steady state
    assert m[0, 0] == 0 and m[-1, 0] < 0.01                     # master fade in / out
    eng.cfg.mute = True
    assert eng.mix(stems).max() == 0


def test_soft_limiter_is_smooth():
    x = np.linspace(-3, 3, 1001, dtype=np.float32)[:, None].repeat(2, 1)
    y = soft_limit(x)
    assert np.abs(y).max() <= 0.89 + 1e-6
    assert np.all(np.diff(y[:, 0]) >= 0)          # monotonic, no folding
    assert np.allclose(y[np.abs(x[:, 0]) < 0.7], x[np.abs(x[:, 0]) < 0.7])


@pytest.mark.parametrize("name", [n for n in SOUND_CUES if n != "music"])
def test_every_effect_generates(name):
    data = preview_cue(name, AudioConfig(sample_rate=SR))
    assert data.ndim == 2 and data.shape[1] == 2 and len(data) > SR * 0.3
    assert np.isfinite(data).all() and np.abs(data).max() > 1e-3


def test_music_preview():
    data = preview_cue("music", AudioConfig(sample_rate=SR), seconds=8)
    assert len(data) == 8 * SR and np.abs(data).max() > 0.01


def test_unknown_preview():
    with pytest.raises(AudioError):
        preview_cue("dubstep", AudioConfig())


def test_generators_are_deterministic():
    a = synth.impact(SR, np.random.default_rng(4))
    b = synth.impact(SR, np.random.default_rng(4))
    assert np.array_equal(a, b)


def test_wav_roundtrip_and_resample(tmp_path):
    t = np.arange(SR) / SR
    x = np.stack([np.sin(2 * np.pi * 440 * t), np.zeros(SR)], 1).astype(np.float32) * 0.5
    p = str(tmp_path / "a.wav")
    write_wav(p, x, SR)
    y = read_audio(p, SR)
    assert y.shape == x.shape and np.abs(y - x).max() < 1e-3
    z = read_audio(p, 44100)
    assert abs(len(z) - 44100) <= 1


def test_missing_and_unsupported_audio(tmp_path):
    with pytest.raises(AudioError, match="not found"):
        read_audio(str(tmp_path / "none.wav"), SR)
    p = tmp_path / "x.aiff"
    p.write_bytes(b"0000")
    with pytest.raises(AudioError, match="Unsupported"):
        read_audio(str(p), SR)


def test_corrupt_audio_without_ffmpeg(tmp_path, monkeypatch):
    p = tmp_path / "bad.mp3"
    p.write_bytes(b"not audio at all")
    monkeypatch.setattr("droneshow.export.find_ffmpeg", lambda: None)
    with pytest.raises(AudioError, match="FFmpeg"):
        read_audio(str(p), SR)


def test_corrupt_audio_with_ffmpeg(tmp_path, ffmpeg):
    p = tmp_path / "bad.ogg"
    p.write_bytes(b"OggS-but-garbage" * 10)
    with pytest.raises(AudioError):
        read_audio(str(p), SR, ffmpeg)


def test_missing_custom_sound_falls_back(plan):
    tl, _ = plan
    eng = AudioEngine(AudioConfig(sample_rate=SR, custom_sounds={"impact": "missing.wav"}, music_file="nope.mp3"))
    x = eng.render_cue(Cue("impact", 0.0, 1.0))
    assert np.abs(x).max() > 0.01
    assert any("impact" in w for w in eng.warnings)


def test_custom_sound_used_and_looped(tmp_path):
    p = str(tmp_path / "amb.wav")
    write_wav(p, np.full((SR // 2, 2), 0.25, np.float32), SR)
    eng = AudioEngine(AudioConfig(sample_rate=SR, custom_sounds={"ambience": p}))
    x = eng.render_cue(Cue("ambience", 0, 3.0, 1.0))
    assert len(x) == 3 * SR and np.allclose(x[SR:SR + 10], 0.25, atol=1e-3)


def test_custom_music_file_replaces_score(tmp_path):
    p = str(tmp_path / "m.wav")
    write_wav(p, np.full((SR, 2), 0.1, np.float32), SR)
    tl = default_timeline(duration=6.0)
    eng = AudioEngine(AudioConfig(sample_rate=SR, music_file=p))
    st = eng.render_stems(tl, [Cue("music", 0, tl.duration, 1.0)])
    assert np.allclose(st["music"][SR * 2:SR * 2 + 5], 0.1, atol=1e-3)


def test_audio_initialisation_failure(monkeypatch):
    import pygame
    monkeypatch.setattr(pygame.mixer, "get_init", lambda: None)

    def fail(*a, **k):
        raise pygame.error("No available audio device")
    monkeypatch.setattr(pygame.mixer, "init", fail)
    live = LiveAudio()
    assert live.ok is False and "audio device" in live.error
    # every control is a safe no-op when audio is unavailable
    live.load({"music": np.zeros((10, 2)), "effects": np.zeros((10, 2))}, SR)
    live.play()
    live.pause()
    live.resume()
    live.stop()
    assert live.preview(np.zeros((10, 2)), SR) is None


def test_live_audio_channels_with_dummy_driver():
    live = LiveAudio(SR)
    if not live.ok:
        pytest.skip("no mixer available on this machine")
    stems = {"music": np.zeros((SR, 2), np.float32), "effects": np.zeros((SR, 2), np.float32)}
    live.load(stems, SR)
    live.set_volumes(0.5, 0.4, 0.8)
    live.play(0.2)
    assert live.ch[live.MUSIC].get_volume() == pytest.approx(0.2, abs=0.01)
    assert live.toggle_mute() is True and live.ch[live.EFFECTS].get_volume() == 0
    live.pause()
    live.resume()
    live.stop(0)


# ---------------------------------------------------------------- parallel render + cache
def _short_show():
    tl = default_timeline([], caption=False, duration=8.0)
    fw = Fireworks(tl.fireworks, np.random.default_rng(1), enabled=True)
    return tl, plan_cues(tl, fw.events(), False)


def test_parallel_render_matches_serial():
    tl, cues = _short_show()
    eng = AudioEngine(AudioConfig(), seed=3)
    a = eng.render_stems(tl, cues, workers=1)
    b = eng.render_stems(tl, cues, workers=4)
    for k in a:
        assert np.array_equal(a[k], b[k])


def test_soundtrack_cache_roundtrip(tmp_path):
    tl, cues = _short_show()
    eng = AudioEngine(AudioConfig(), seed=3)
    calls = []
    first = eng.cached_stems(tl, cues, cache_dir=str(tmp_path), progress=calls.append)
    assert len(list(tmp_path.glob("stems_*.npz"))) == 1
    eng.render_stems = lambda *a, **k: (_ for _ in ()).throw(AssertionError("should load from cache"))
    second = eng.cached_stems(tl, cues, cache_dir=str(tmp_path))
    for k in first:
        assert second[k].shape == first[k].shape
        assert np.abs(second[k] - first[k]).max() < 2e-3          # stored as float16
    assert calls and calls[-1] == pytest.approx(1.0)


def test_cache_key_changes_with_settings():
    tl, cues = _short_show()
    a = AudioEngine(AudioConfig(), seed=3).cache_key(tl, cues)
    assert a == AudioEngine(AudioConfig(), seed=3).cache_key(tl, cues)
    assert a != AudioEngine(AudioConfig(), seed=4).cache_key(tl, cues)
    assert a != AudioEngine(AudioConfig(), seed=3).cache_key(tl, cues[:-1])


def test_unwritable_cache_still_renders(tmp_path):
    tl, cues = _short_show()
    blocker = tmp_path / "file"
    blocker.write_text("x")
    stems = AudioEngine(AudioConfig(), seed=3).cached_stems(tl, cues, cache_dir=str(blocker / "sub"))
    assert len(stems["music"]) == int(round(tl.duration * 44100))
