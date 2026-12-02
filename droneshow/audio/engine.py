# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Sound engine: derives a cue sheet from the show timeline, renders music and effects
stems sample-accurately, and mixes them with independent volumes.

The engine is independent of the renderer - it only needs the :class:`Timeline` and the
firework schedule, which is exactly what makes sound and picture line up frame-for-frame.
Exported stems are always exactly ``round(duration * sample_rate)`` samples long.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

import numpy as np

from ..about import VERSION
from ..config import SOUND_CUES, AudioConfig
from ..errors import AudioError
from ..timeline import Timeline
from . import synth
from .audio_io import read_audio
from .dsp import add_at
from .music import score

log = logging.getLogger("droneshow.audio")

LOOPED = {"ambience", "buzz", "wind", "music"}
# category -> (max overlapping, overlap window seconds, minimum gap seconds)
LIMITS = {
    "firework_burst": (4, 1.5, 0.09),
    "firework_launch": (3, 1.0, 0.18),
    "whoosh": (1, 0.8, 0.8),
    "impact": (2, 2.0, 0.6),
    "transform": (2, 2.0, 0.5),
}


CACHE_KEEP = 4   # soundtracks kept in the cache


def default_cache_dir() -> str:
    """Per-user cache folder (override with DRONESHOW_CACHE_DIR)."""
    env = os.environ.get("DRONESHOW_CACHE_DIR")
    if env:
        return env
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") or         os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "droneshow", "audio")


@dataclass
class Cue:
    name: str
    start: float
    duration: float = 0.0
    gain: float = 1.0
    pan: float = 0.0
    params: dict = field(default_factory=dict)


def _intensity_fn(tl: Timeline):
    def f(t):
        ph = tl.phase_at(min(max(t, 0), tl.duration - 1e-6))
        fm, tr = ph.formation, ph.transitioning
        if fm == "ground":
            return 0.15
        if fm == "vortex":
            return 0.45 + 0.05 * ph.progress if tr else 0.52
        if fm == "sphere":
            return 0.62 if tr else 0.7
        if fm == "portrait":
            return 0.85 if tr else 1.0
        if fm == "caption":
            return 0.9
        return 0.76 if tr else 0.72
    return f


def plan_cues(tl: Timeline, fw_events: Sequence = (), applause: bool = False) -> List[Cue]:
    D = tl.duration
    cues: List[Cue] = [Cue("ambience", 0.0, D, 0.55), Cue("music", 0.0, D, 1.0)]
    segs = tl.segments
    launch_t = None
    for k, s in enumerate(segs):
        if k == 0 or s.formation == segs[k - 1].formation:
            continue
        nxt = segs[k + 1].start if k + 1 < len(segs) else D
        formed = s.start + s.transition
        if s.style == "launch":
            launch_t = s.start if launch_t is None else launch_t
            cues.append(Cue("startup", max(0.0, s.start - 1.2), 1.4, 0.7))
            cues.append(Cue("takeoff", s.start, max(s.transition, 0.5), 0.8))
            cues.append(Cue("riser", s.start, max(s.transition, 0.5), 0.6))
        elif s.transition > 0:
            cues.append(Cue("transform", s.start, s.transition, 0.55))
            if s.formation in ("portrait", "caption"):
                cues.append(Cue("riser", s.start + s.transition * 0.3, s.transition * 0.7, 0.45))
        if s.formation == "vortex":
            end = segs[k + 1].start + segs[k + 1].transition * 0.6 if k + 1 < len(segs) else D
            cues.append(Cue("wind", s.start + s.transition * 0.4, end - s.start - s.transition * 0.4, 0.7))
        if s.formation in ("sphere", "double_sphere") and s.transition > 0:
            cues.append(Cue("impact", formed, 3.5, 0.9))
            beat = 60.0 / tl.bpm
            t = formed + 4 * beat
            i = 0
            while t < nxt - 0.5:   # sphere rotation whooshes, one per bar, on the beat grid
                t_q = round(t / beat) * beat
                cues.append(Cue("whoosh", t_q - 0.45, 0.9, 0.35, 0.0, {"direction": (-1) ** i}))
                t += 4 * beat
                i += 1
        elif s.formation == "portrait" and s.transition > 0:
            cues.append(Cue("reveal", formed, 5.0, 0.95))
            if applause:
                cues.append(Cue("applause", formed + 0.8, max(1.0, D - formed - 0.8), 0.45))
        elif s.formation == "caption":
            cues.append(Cue("impact", formed, 3.0, 0.6))
        elif s.transition > 0 and s.formation not in ("vortex",):
            cues.append(Cue("impact", formed, 2.5, 0.45))
    if launch_t is not None:
        cues.append(Cue("buzz", launch_t, D - launch_t, 0.5))
    for w in tl.sparkles:
        cues.append(Cue("sparkle", w.start, max(0.2, w.end - w.start), 0.5 * w.amount))
    for e in fw_events:
        if 0 <= e.t < D:
            name = "firework_launch" if e.kind == "launch" else "firework_burst"
            cues.append(Cue(name, e.t, 1.2 if e.kind == "launch" else 3.2, e.gain, e.pan,
                            {"style": e.style, "distance": 1.0 / max(e.gain, 0.3)}))
    return limit_overlaps(sorted(cues, key=lambda c: c.start))


def limit_overlaps(cues: List[Cue]) -> List[Cue]:
    """Drop or attenuate cues so the same category never piles up."""
    out, recent = [], {}
    for c in cues:
        lim = LIMITS.get(c.name)
        if lim is None:
            out.append(c)
            continue
        mx, win, gap = lim
        hist = [t for t in recent.get(c.name, []) if c.start - t < win]
        if hist and c.start - hist[-1] < gap:
            continue
        if len(hist) >= mx:
            continue
        c.gain *= 1.0 / np.sqrt(1 + 0.5 * len(hist))
        hist.append(c.start)
        recent[c.name] = hist
        out.append(c)
    return out


class AudioEngine:
    def __init__(self, cfg: AudioConfig, seed: int = 7):
        self.cfg = cfg.validate()
        self.sr = cfg.sample_rate
        self.seed = seed
        self._custom: Dict[str, Optional[np.ndarray]] = {}
        self.warnings: List[str] = []

    # -- custom sounds ----------------------------------------------------------------------------
    def _custom_sound(self, name: str) -> Optional[np.ndarray]:
        path = self.cfg.music_file if name == "music" else self.cfg.custom_sounds.get(name)
        if not path:
            return None
        if name not in self._custom:
            try:
                self._custom[name] = read_audio(path, self.sr)
            except AudioError as e:
                msg = f"custom sound for '{name}' ignored, using the built-in sound ({e})"
                log.warning(msg)
                self.warnings.append(msg)
                self._custom[name] = None
        return self._custom[name]

    def _fit(self, x: np.ndarray, n: int, loop: bool) -> np.ndarray:
        if len(x) == 0:
            return np.zeros((n, 2), np.float32)
        if loop and len(x) < n:
            reps = int(np.ceil(n / len(x)))
            x = np.tile(x, (reps, 1))
        x = x[:n].copy()
        f = min(len(x), int(0.05 * self.sr))
        if f:
            x[-f:] *= np.linspace(1, 0, f)[:, None]
        return x

    # -- rendering ------------------------------------------------------------------------------
    def render_cue(self, cue: Cue, tl: Optional[Timeline] = None) -> np.ndarray:
        sr = self.sr
        rng = np.random.default_rng(zlib.crc32(f"{cue.name}|{cue.start:.3f}|{self.seed}".encode()))
        custom = self._custom_sound(cue.name)
        n = max(1, int(cue.duration * sr))
        if custom is not None:
            return self._fit(custom, n if cue.name in LOOPED else max(n, len(custom)), cue.name in LOOPED) * cue.gain
        g = synth.GENERATORS
        name, d = cue.name, cue.duration
        if name == "music":
            if tl is None:
                raise AudioError("music cue needs the timeline")
            resolve = next((s.start + s.transition for s in tl.segments if s.formation == "portrait"), None)
            x = score(d, sr, tl.bpm, _intensity_fn(tl), resolve, rng)
        elif name == "buzz":
            lv = None
            if tl is not None:
                ts = cue.start + np.arange(n) / sr
                grid = np.arange(cue.start, cue.start + d + 0.1, 0.1)
                vals = []
                for t in grid:
                    ph = tl.phase_at(min(t, tl.duration - 1e-6))
                    v = 0.55 if not ph.transitioning else 0.9
                    if ph.formation == "vortex" and ph.transitioning:
                        v = 0.25 + 0.75 * ph.progress
                    vals.append(v)
                lv = np.interp(ts, grid, vals).astype(np.float32)
                lv[-min(n, int(1.5 * sr)):] *= np.linspace(1, 0, min(n, int(1.5 * sr)))
            x = g["buzz"](sr, rng, dur=d, level=lv)
        elif name in ("firework_launch",):
            x = g[name](sr, rng, dur=d, pan_pos=cue.pan)
        elif name == "firework_burst":
            x = g[name](sr, rng, style=cue.params.get("style", "peony"), pan_pos=cue.pan,
                        distance=cue.params.get("distance", 1.0))
        elif name == "whoosh":
            x = g[name](sr, rng, dur=d, direction=cue.params.get("direction", 1.0))
        elif name in ("impact",):
            x = g[name](sr, rng, dur=max(d, 1.0))
        elif name in g:
            x = g[name](sr, rng, dur=max(d, 0.2))
        else:
            raise AudioError(f"Unknown sound cue {name!r}")
        return x.astype(np.float32) * cue.gain

    def render_stems(self, tl: Timeline, cues: List[Cue], duration: Optional[float] = None,
                     progress=None, workers: Optional[int] = None) -> Dict[str, np.ndarray]:
        """Render every cue onto the music and effects stems.

        Cues are independent and deterministically seeded, so they render in parallel threads
        (NumPy's FFT/convolution work releases the GIL); results are summed in cue order, so
        the output is identical to a serial render.
        """
        D = tl.duration if duration is None else duration
        n = int(round(D * self.sr))
        music = np.zeros((n, 2), np.float32)
        fx = np.zeros((n, 2), np.float32)
        todo = [c for c in cues if c.start < D]
        for c in todo:                      # load custom files once, before the threads start
            self._custom_sound(c.name)
        workers = workers or min(8, os.cpu_count() or 1)
        results: Dict[int, np.ndarray] = {}
        if workers > 1 and len(todo) > 1:
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futs = {ex.submit(self.render_cue, c, tl): i for i, c in enumerate(todo)}
                for k, f in enumerate(as_completed(futs)):
                    results[futs[f]] = f.result()
                    if progress:
                        progress((k + 1) / len(todo))
        else:
            for i, c in enumerate(todo):
                results[i] = self.render_cue(c, tl)
                if progress:
                    progress((i + 1) / len(todo))
        for i, c in enumerate(todo):
            add_at(music if c.name == "music" else fx, results[i], int(round(c.start * self.sr)))
        return {"music": music, "effects": fx}

    # -- cache ----------------------------------------------------------------------------------
    def cache_key(self, tl: Timeline, cues: List[Cue], duration: Optional[float] = None) -> str:
        """Hash of everything that changes the stems (timeline, cue sheet, custom files, version)."""
        files = {}
        for name in ["music", *sorted(self.cfg.custom_sounds)]:
            path = self.cfg.music_file if name == "music" else self.cfg.custom_sounds.get(name)
            if path and os.path.isfile(path):
                st = os.stat(path)
                files[name] = [os.path.abspath(path), st.st_size, int(st.st_mtime)]
        data = {
            "v": VERSION, "sr": self.sr, "seed": self.seed, "duration": duration, "files": files,
            "timeline": tl.to_dict(),
            "cues": [[c.name, round(c.start, 4), round(c.duration, 4), round(c.gain, 4), round(c.pan, 4),
                      sorted((k, str(v)) for k, v in c.params.items())] for c in cues],
        }
        return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()[:32]

    def cached_stems(self, tl: Timeline, cues: List[Cue], duration: Optional[float] = None,
                     progress=None, cache_dir: Optional[str] = None) -> Dict[str, np.ndarray]:
        """``render_stems`` with a small on-disk cache: re-running the same show starts instantly.

        The cache is an optimisation only. Any read or write problem falls back to rendering.
        """
        cache_dir = cache_dir or default_cache_dir()
        path = os.path.join(cache_dir, f"stems_{self.cache_key(tl, cues, duration)}.npz")
        try:
            with np.load(path) as z:
                stems = {k: z[k].astype(np.float32) for k in ("music", "effects")}
            if progress:
                progress(1.0)
            os.utime(path)
            return stems
        except (OSError, KeyError, ValueError):
            pass
        stems = self.render_stems(tl, cues, duration, progress)
        try:
            os.makedirs(cache_dir, exist_ok=True)
            tmp = path + ".tmp.npz"
            np.savez(tmp, music=stems["music"].astype(np.float16), effects=stems["effects"].astype(np.float16))
            os.replace(tmp, path)
            old = sorted((os.path.join(cache_dir, f) for f in os.listdir(cache_dir) if f.startswith("stems_")),
                         key=os.path.getmtime)
            for f in old[:-CACHE_KEEP]:
                os.remove(f)
        except OSError as e:
            log.info("soundtrack cache not written: %s", e)
        return stems

    def mix(self, stems: Dict[str, np.ndarray]) -> np.ndarray:
        c = self.cfg
        n = len(stems["music"])
        if c.mute or not c.enabled:
            return np.zeros((n, 2), np.float32)
        out = stems["music"] * c.music_volume + stems["effects"] * c.effects_volume
        out *= c.master_volume
        # master fades so reverb tails / ambience never start or stop abruptly
        fi = min(n, int(0.4 * self.sr))
        fo = min(n, int(min(1.5, n / self.sr * 0.1) * self.sr))
        if fi:
            out[:fi] *= (np.linspace(0, 1, fi) ** 2)[:, None]
        if fo:
            out[n - fo:] *= (np.linspace(1, 0, fo) ** 2)[:, None]
        return soft_limit(out)


def soft_limit(x: np.ndarray, ceiling: float = 0.89) -> np.ndarray:
    """Transparent below the knee, smooth tanh saturation above it - never hard clips."""
    knee = ceiling * 0.8
    a = np.abs(x)
    over = a > knee
    if over.any():
        y = x.copy()
        span = ceiling - knee
        y[over] = np.sign(x[over]) * (knee + span * np.tanh((a[over] - knee) / span))
        return y.astype(np.float32)
    return x.astype(np.float32)


def preview_cue(name: str, cfg: AudioConfig, seconds: float = 4.0) -> np.ndarray:
    """Standalone preview of one sound (used by --preview-sound and the web sound panel)."""
    if name not in SOUND_CUES:
        raise AudioError(f"Unknown sound {name!r}. Available: {', '.join(SOUND_CUES)}")
    eng = AudioEngine(cfg)
    if name == "music":
        from ..timeline import default_timeline
        tl = default_timeline()
        x = eng.render_cue(Cue("music", 0.0, min(tl.duration, max(seconds, 8.0))), tl)
        f = min(len(x), int(1.0 * eng.sr))
        x = x[: int(max(seconds, 8.0) * eng.sr)]
        x[-f:] *= np.linspace(1, 0, f)[:, None]
    else:
        dur = {"firework_burst": 3.2, "firework_launch": 1.2, "startup": 1.4, "whoosh": 0.9}.get(name, seconds)
        x = eng.render_cue(Cue(name, 0.0, dur, 1.0, 0.0, {"style": "crackle"}))
    vol = cfg.effects_volume if name != "music" else cfg.music_volume
    return soft_limit(x * vol * cfg.master_volume)
