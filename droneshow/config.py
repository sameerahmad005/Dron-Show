# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Show configuration, quality presets and validation.

Every user-facing value (CLI, timeline JSON, web API) passes through
:func:`ShowConfig.validate` so the engine never sees out-of-range input.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, fields
from typing import Dict, List, Optional, Tuple

from .errors import ConfigError

# ---------------------------------------------------------------------------
# Quality presets
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Quality:
    name: str
    export_size: Tuple[int, int]   # default export resolution (portrait)
    drones: int                    # default drone count
    taps: int                      # splat kernel: 1 (point), 9 (3x3) or 21 (5x5 disc)
    bloom_levels: int              # 0, 1 or 2
    bloom_full_res_upscale: bool   # smooth upscale to full res (else half-res + nearest)
    trail_decay: float             # 0..1 per frame at 30 fps (higher = longer trails)
    firework_density: float
    firework_streak: int           # samples per firework particle
    star_density: float
    x264_preset: str
    crf: int


QUALITY_PRESETS: Dict[str, Quality] = {
    "low": Quality("low", (540, 960), 3000, 1, 1, False, 0.55, 0.5, 2, 0.6, "veryfast", 23),
    "medium": Quality("medium", (720, 1280), 5000, 9, 2, False, 0.65, 0.75, 3, 0.8, "faster", 20),
    "high": Quality("high", (1080, 1920), 7000, 21, 2, True, 0.70, 1.0, 4, 1.0, "medium", 18),
    "ultra": Quality("ultra", (2160, 3840), 12000, 21, 2, True, 0.72, 1.3, 5, 1.2, "slow", 16),
}

COLOR_PROFILES = ("warm", "photo", "white", "gold", "ice", "neon", "sunset")
BG_MODES = ("auto", "ai", "keep")
FORMATIONS = ("spiral", "helix", "double_sphere", "heart", "star", "wave", "logo", "text", "portrait",
              "custom", "sphere", "vortex")
EXTRA_FORMATIONS = ("spiral", "helix", "double_sphere", "heart", "star", "wave", "logo", "text", "custom",
                    "sphere", "vortex")
SOUND_CUES = ("startup", "takeoff", "buzz", "riser", "wind", "impact", "transform", "sparkle",
              "firework_launch", "firework_burst", "ambience", "reveal", "applause", "whoosh", "music")
THEMES = {
    "electric": (0.35, 0.62, 1.0), "violet": (0.66, 0.45, 1.0), "gold": (1.0, 0.78, 0.35),
    "cyan": (0.30, 0.95, 1.0), "rose": (1.0, 0.45, 0.68), "white": (0.95, 0.95, 1.0),
    "emerald": (0.30, 1.0, 0.62),
}

LIMITS = {
    "drones": (0, 50000),
    "fps": (1, 120),
    "duration": (5.0, 600.0),
    "width": (64, 7680),
    "height": (64, 7680),
    "dark_cut": (0.0, 60.0),
    "brightness": (0.2, 2.0),
    "contrast": (0.0, 3.0),
    "density": (0.25, 2.0),
    "detail": (0.0, 1.0),
    "volume": (0.0, 1.0),
    "text_len": (0, 40),
}

_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def parse_size(value: str) -> Tuple[int, int]:
    """Parse ``"1280x720"`` -> (1280, 720). Raises ConfigError on bad input."""
    if not isinstance(value, str):
        raise ConfigError(f"Invalid resolution {value!r}: expected WIDTHxHEIGHT, e.g. 1080x1920")
    m = re.fullmatch(r"\s*(\d+)\s*[xX×]\s*(\d+)\s*", value)
    if not m:
        raise ConfigError(f"Invalid resolution {value!r}: expected WIDTHxHEIGHT, e.g. 1080x1920")
    w, h = int(m.group(1)), int(m.group(2))
    _check_size(w, h)
    return w, h


def _check_size(w, h):
    lo, hi = LIMITS["width"]
    for name, v in (("width", w), ("height", h)):
        if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
            raise ConfigError(f"Invalid resolution: {name} must be an integer between {lo} and {hi} (got {v!r})")


def parse_color(value) -> Tuple[float, float, float]:
    """Theme name or ``#rrggbb`` -> RGB floats 0..1."""
    if isinstance(value, (tuple, list)) and len(value) == 3:
        return tuple(float(min(max(c, 0.0), 1.0)) for c in value)  # type: ignore[return-value]
    if isinstance(value, str):
        if value.lower() in THEMES:
            return THEMES[value.lower()]
        m = _HEX.match(value.strip())
        if m:
            h = m.group(1)
            return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]
    raise ConfigError(f"Invalid colour {value!r}: use a theme ({', '.join(THEMES)}) or #rrggbb")


@dataclass
class AudioConfig:
    enabled: bool = True
    master_volume: float = 0.9
    music_volume: float = 0.7
    effects_volume: float = 0.85
    mute: bool = False
    music_file: Optional[str] = None          # custom music; None = original generated score
    custom_sounds: Dict[str, str] = field(default_factory=dict)  # cue -> file
    applause: bool = False
    sample_rate: int = 44100

    def validate(self):
        lo, hi = LIMITS["volume"]
        for n in ("master_volume", "music_volume", "effects_volume"):
            v = getattr(self, n)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not lo <= v <= hi:
                raise ConfigError(f"{n} must be between {lo} and {hi} (got {v!r})")
        if self.sample_rate not in (22050, 32000, 44100, 48000):
            raise ConfigError("sample_rate must be 22050, 32000, 44100 or 48000")
        for cue in self.custom_sounds:
            if cue not in SOUND_CUES:
                raise ConfigError(f"Unknown sound cue {cue!r}. Valid cues: {', '.join(SOUND_CUES)}")
        return self


@dataclass
class ShowConfig:
    photo: Optional[str] = None
    drones: Optional[int] = None              # None -> quality preset default
    width: Optional[int] = None
    height: Optional[int] = None
    fps: int = 30
    duration: Optional[float] = None          # None -> timeline natural length
    quality: str = "high"
    text: Optional[str] = None
    color: str = "warm"                       # portrait colour profile
    theme: str = "electric"                   # swarm/formation accent colour
    bg: str = "auto"
    dark_cut: float = 16.0
    invert: bool = False
    brightness: float = 1.0
    contrast: float = 1.0
    density: float = 1.0
    detail: float = 0.5
    rotate: int = 0
    formations: List[str] = field(default_factory=list)  # extra formations between sphere and portrait
    timeline_file: Optional[str] = None
    custom_formation: Optional[str] = None
    logo: Optional[str] = None
    fireworks: bool = True
    seed: int = 7
    audio: AudioConfig = field(default_factory=AudioConfig)

    # -- derived ------------------------------------------------------------
    @property
    def preset(self) -> Quality:
        return QUALITY_PRESETS[self.quality]

    def resolved_drones(self) -> int:
        n = self.preset.drones if self.drones is None else self.drones
        return int(round(n * self.density)) if self.drones is None else int(n)

    def resolved_size(self, live: bool = False) -> Tuple[int, int]:
        if self.width and self.height:
            w, h = self.width, self.height
        elif live:
            w, h = 1280, 720
        else:
            w, h = self.preset.export_size
        return w // 2 * 2, h // 2 * 2

    # -- validation -----------------------------------------------------------
    def validate(self) -> "ShowConfig":
        def num(name, v, lo, hi, integer=False):
            ok_type = isinstance(v, int) if integer else isinstance(v, (int, float))
            if isinstance(v, bool) or not ok_type or v != v or not lo <= v <= hi:
                kind = "an integer" if integer else "a number"
                raise ConfigError(f"Invalid {name}: must be {kind} between {lo} and {hi} (got {v!r})")

        if self.quality not in QUALITY_PRESETS:
            raise ConfigError(f"Unknown quality {self.quality!r}. Choose: {', '.join(QUALITY_PRESETS)}")
        if self.drones is not None:
            num("drone count", self.drones, *LIMITS["drones"], integer=True)
        num("FPS", self.fps, *LIMITS["fps"], integer=True)
        if self.duration is not None:
            num("duration", self.duration, *LIMITS["duration"])
        if (self.width is None) != (self.height is None):
            raise ConfigError("Invalid resolution: give both width and height")
        if self.width is not None:
            _check_size(self.width, self.height)
        num("dark_cut", self.dark_cut, *LIMITS["dark_cut"])
        num("brightness", self.brightness, *LIMITS["brightness"])
        num("contrast", self.contrast, *LIMITS["contrast"])
        num("density", self.density, *LIMITS["density"])
        num("detail", self.detail, *LIMITS["detail"])
        if self.rotate not in (0, 90, 180, 270):
            raise ConfigError("rotate must be 0, 90, 180 or 270")
        if self.color not in COLOR_PROFILES:
            raise ConfigError(f"Unknown colour profile {self.color!r}. Choose: {', '.join(COLOR_PROFILES)}")
        parse_color(self.theme)
        if self.bg not in BG_MODES:
            raise ConfigError(f"Unknown background mode {self.bg!r}. Choose: {', '.join(BG_MODES)}")
        if self.text is not None:
            if not isinstance(self.text, str) or len(self.text) > LIMITS["text_len"][1]:
                raise ConfigError(f"text must be at most {LIMITS['text_len'][1]} characters")
            self.text = self.text.strip() or None
        bad = [f for f in self.formations if f not in EXTRA_FORMATIONS]
        if bad:
            raise ConfigError(f"Unknown formation(s) {bad}. Choose from: {', '.join(EXTRA_FORMATIONS)}")
        if "custom" in self.formations and not self.custom_formation:
            raise ConfigError("The 'custom' formation needs --custom-formation FILE (.json, .csv or image)")
        if not isinstance(self.seed, int) or isinstance(self.seed, bool):
            raise ConfigError("seed must be an integer")
        self.audio.validate()
        return self

    # -- (de)serialisation (used by the render service) -------------------------
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ShowConfig":
        if not isinstance(data, dict):
            raise ConfigError("config must be a JSON object")
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ConfigError(f"Unknown config field(s): {sorted(unknown)}")
        data = dict(data)
        audio = data.pop("audio", None) or {}
        if not isinstance(audio, dict):
            raise ConfigError("audio must be an object")
        a_known = {f.name for f in fields(AudioConfig)}
        if set(audio) - a_known:
            raise ConfigError(f"Unknown audio field(s): {sorted(set(audio) - a_known)}")
        cfg = cls(**data, audio=AudioConfig(**audio))
        return cfg.validate()
