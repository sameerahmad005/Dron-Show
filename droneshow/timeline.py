# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Configurable show timeline.

A timeline is a list of *segments*. Segment ``k`` begins at ``start``; during the first
``transition`` seconds drones fly from the previous formation into this one, then they hold
it until the next segment starts. Camera key frames, firework windows, sparkle windows and
fades live here too, and the sound engine derives every cue from this same object, which is
what keeps picture and sound in sync.

Default (33 s) show::

    0-3   intro           night sky, stars, ambience
    3-7   launch          drones lift off from the skyline
    7-11  vortex          rotating funnel vortex
    11-15 sphere_forming  vortex collapses into a glowing sphere
    15-19 sphere          sphere rotates
    19-24 portrait_forming sphere transforms into the portrait
    24-30 reveal          portrait reveal, sparkles, fireworks
    30-33 finale          final shot (+ optional caption)
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import List, Optional, Sequence

from .errors import ConfigError

TRANSITION_STYLES = ("launch", "swirl", "burst", "morph", "cascade")


@dataclass
class Segment:
    formation: str
    start: float
    transition: float = 0.0
    style: str = "morph"
    label: Optional[str] = None             # hold-phase name
    transition_label: Optional[str] = None  # transition-phase name

    @property
    def hold_name(self):
        return self.label or self.formation

    @property
    def transition_name(self):
        return self.transition_label or f"{self.formation}_forming"


@dataclass
class CameraKey:
    t: float
    yaw: float = 0.0       # radians
    pitch: float = 0.0
    roll: float = 0.0
    dist: float = 2.3      # camera distance (smaller = closer)
    target_y: float = 0.0  # look-at height


@dataclass
class Window:
    start: float
    end: float
    amount: float = 1.0


@dataclass
class Phase:
    index: int
    name: str
    formation: str
    transitioning: bool
    progress: float        # 0..1 within the transition or the hold
    segment: Segment


@dataclass
class Timeline:
    segments: List[Segment]
    duration: float
    camera: List[CameraKey] = field(default_factory=list)
    fireworks: List[Window] = field(default_factory=list)
    sparkles: List[Window] = field(default_factory=list)
    shimmer_after: Optional[float] = None    # light sweep over the portrait once formed
    fade_in: float = 0.6
    fade_out: float = 1.0
    bpm: float = 96.0

    # ------------------------------------------------------------------------------
    def validate(self) -> "Timeline":
        if not self.segments:
            raise ConfigError("Timeline needs at least one segment")
        if not (0 < self.duration <= 600):
            raise ConfigError(f"Timeline duration must be in (0, 600] (got {self.duration})")
        prev = -1.0
        for k, s in enumerate(self.segments):
            if s.style not in TRANSITION_STYLES:
                raise ConfigError(f"Segment {k}: unknown transition style {s.style!r}")
            if s.start < 0 or s.transition < 0:
                raise ConfigError(f"Segment {k}: start/transition must be >= 0")
            if s.start <= prev and k:
                raise ConfigError(f"Segment {k} ({s.formation}) starts before the previous one")
            nxt = self.segments[k + 1].start if k + 1 < len(self.segments) else self.duration
            if s.start + s.transition > nxt + 1e-6:
                raise ConfigError(f"Segment {k} ({s.formation}): transition overruns the next segment")
            prev = s.start
        if self.segments[0].start != 0:
            raise ConfigError("First segment must start at 0")
        for w in self.fireworks + self.sparkles:
            if w.end < w.start:
                raise ConfigError("Window end must be after start")
        if self.bpm <= 0:
            raise ConfigError("bpm must be positive")
        return self

    def formations(self) -> List[str]:
        out = []
        for s in self.segments:
            if s.formation not in out:
                out.append(s.formation)
        return out

    def index_at(self, t: float) -> int:
        k = 0
        for i, s in enumerate(self.segments):
            if t >= s.start:
                k = i
        return k

    def phase_at(self, t: float) -> Phase:
        k = self.index_at(t)
        s = self.segments[k]
        end = self.segments[k + 1].start if k + 1 < len(self.segments) else self.duration
        if k > 0 and s.transition > 0 and t < s.start + s.transition:
            return Phase(k, s.transition_name, s.formation, True, (t - s.start) / s.transition, s)
        h0 = s.start + (s.transition if k > 0 else 0)
        prog = (t - h0) / max(end - h0, 1e-6)
        return Phase(k, s.hold_name, s.formation, False, min(max(prog, 0.0), 1.0), s)

    def window_amount(self, windows: Sequence[Window], t: float, ramp: float = 0.6) -> float:
        a = 0.0
        for w in windows:
            if w.start - ramp < t < w.end + ramp:
                up = min(1.0, (t - w.start + ramp) / ramp)
                down = min(1.0, (w.end + ramp - t) / ramp)
                a = max(a, w.amount * max(0.0, min(up, down)))
        return a

    def beat(self, t: float) -> float:
        """0..1 pulse on each musical beat (decays quickly). Drives subtle light pulses."""
        if t < 0:
            return 0.0
        ph = (t * self.bpm / 60.0) % 1.0
        return (1.0 - ph) ** 6

    # -- serialisation ------------------------------------------------------------------
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Timeline":
        try:
            segs = [Segment(**s) for s in d["segments"]]
            cam = [CameraKey(**c) for c in d.get("camera", [])]
            fw = [Window(**w) for w in d.get("fireworks", [])]
            sp = [Window(**w) for w in d.get("sparkles", [])]
            kw = {k: d[k] for k in ("shimmer_after", "fade_in", "fade_out", "bpm") if k in d}
            tl = cls(segs, float(d["duration"]), cam, fw, sp, **kw)
        except (KeyError, TypeError, ValueError) as e:
            raise ConfigError(f"Invalid timeline: {e}") from e
        return tl.validate()

    @classmethod
    def load(cls, path: str) -> "Timeline":
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            raise ConfigError(f"Cannot read timeline {path}: {e}") from e
        return cls.from_dict(data)

    def save(self, path: str):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)

    def scaled(self, duration: float) -> "Timeline":
        """Uniformly stretch/compress the whole timeline to a new duration."""
        if duration <= 0:
            raise ConfigError("duration must be positive")
        f = duration / self.duration
        sc = lambda v: None if v is None else v * f  # noqa: E731
        return Timeline(
            [Segment(s.formation, s.start * f, s.transition * f, s.style, s.label, s.transition_label)
             for s in self.segments],
            duration,
            [CameraKey(c.t * f, c.yaw, c.pitch, c.roll, c.dist, c.target_y) for c in self.camera],
            [Window(w.start * f, w.end * f, w.amount) for w in self.fireworks],
            [Window(w.start * f, w.end * f, w.amount) for w in self.sparkles],
            sc(self.shimmer_after), min(self.fade_in, duration * 0.1), min(self.fade_out, duration * 0.1), self.bpm,
        ).validate()


def default_timeline(extras: Sequence[str] = (), caption: bool = False, duration: Optional[float] = None,
                     portrait: bool = True, fireworks: bool = True) -> Timeline:
    """The cinematic default show, optionally with extra formations between sphere and portrait."""
    segs = [
        Segment("ground", 0.0, 0.0, "morph", "intro"),
        Segment("vortex", 3.0, 4.0, "launch", "vortex", "launch"),
        Segment("sphere", 11.0, 4.0, "swirl", "sphere", "sphere_forming"),
    ]
    cam = [
        CameraKey(0.0, yaw=0.0, pitch=-0.04, dist=2.6, target_y=0.0),
        CameraKey(3.0, yaw=0.0, pitch=-0.03, dist=2.6, target_y=0.0),
        CameraKey(7.0, yaw=0.10, pitch=0.02, dist=2.45, target_y=0.0),
        CameraKey(11.0, yaw=-0.12, pitch=0.05, dist=2.35, target_y=0.02),
        CameraKey(15.0, yaw=0.0, pitch=0.02, dist=2.05, target_y=0.03),
        CameraKey(19.0, yaw=0.08, pitch=0.0, dist=2.15, target_y=0.03),
    ]
    t = 19.0
    styles = ("burst", "cascade", "morph", "swirl")
    for i, name in enumerate(extras):
        segs.append(Segment(name, t, 3.0, styles[i % len(styles)], name, f"{name}_forming"))
        cam.append(CameraKey(t + 3.0, yaw=0.12 * (-1) ** i, pitch=0.03, dist=2.2, target_y=0.03))
        t += 5.0
    shift = t - 19.0
    if portrait:
        segs.append(Segment("portrait", t, 5.0, "cascade", "reveal", "portrait_forming"))
        segs.append(Segment("caption" if caption else "portrait", t + 11.0, 1.8 if caption else 0.0, "morph",
                            "finale", "finale"))
        cam += [
            CameraKey(t + 5.0, yaw=0.0, pitch=0.0, dist=2.3, target_y=0.03),
            CameraKey(t + 8.0, yaw=0.10, pitch=0.02, dist=2.25, target_y=0.03),
            CameraKey(t + 11.0, yaw=-0.06, pitch=0.0, dist=2.3, target_y=0.03),
            CameraKey(t + 14.0, yaw=0.0, pitch=-0.03, dist=2.75, target_y=0.0),
        ]
        total = 33.0 + shift
        fw = [Window(t + 5.0, t + 11.6, 1.0)] if fireworks else []
        sp = [Window(t + 1.0, t + 9.0, 1.0)]
        shimmer = t + 5.0
    else:
        segs[-1].label = segs[-1].label  # keep
        total = t + 6.0
        fw = [Window(t, t + 5.5, 1.0)] if fireworks else []
        sp = [Window(t - 3.0, t + 3.0, 0.6)]
        shimmer = None
        cam.append(CameraKey(total, yaw=0.0, pitch=-0.03, dist=2.75, target_y=0.0))
    tl = Timeline(segs, total, cam, fw, sp, shimmer).validate()
    if duration is not None and abs(duration - total) > 1e-6:
        tl = tl.scaled(duration)
    return tl
