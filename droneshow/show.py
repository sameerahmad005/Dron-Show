# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Assembles a complete show (photo -> formations -> choreography -> camera -> frames)."""
from __future__ import annotations

import logging
import math
import os
from typing import Callable, Iterable, Optional

import numpy as np

from .camera import Camera, Projector
from .choreography import Choreographer
from .config import ShowConfig, parse_color
from .errors import ConfigError
from .fireworks import Fireworks
from .formations import FormationContext, caption_points, make_formation
from .mathutil import hash01, sstep
from .photo import discover_photo, load_image
from .portrait import PointSet, PortraitOptions, build_portrait
from .timeline import Timeline, default_timeline

log = logging.getLogger("droneshow")

ELECTRIC = np.array([0.75, 0.88, 1.0], np.float32)


def build_timeline(cfg: ShowConfig) -> Timeline:
    if cfg.timeline_file:
        tl = Timeline.load(cfg.timeline_file)
        if cfg.duration is not None and abs(cfg.duration - tl.duration) > 1e-6:
            tl = tl.scaled(cfg.duration)
        if not cfg.fireworks:
            tl.fireworks = []
        return tl
    return default_timeline(cfg.formations, caption=bool(cfg.text), duration=cfg.duration,
                            fireworks=cfg.fireworks)


class Show:
    def __init__(self, cfg: ShowConfig, width: int, height: int, timeline: Optional[Timeline] = None,
                 search_dirs: Iterable[str] = (), status: Callable[[str], None] = lambda s: None):
        cfg.validate()
        self.cfg = cfg
        self.W, self.H = width, height
        self.U = min(width, height * 9 / 16)
        self.half_w = width / (2 * self.U)
        self.half_h = height / (2 * self.U)
        self.tl = timeline or build_timeline(cfg)
        self.duration = self.tl.duration
        rng = np.random.default_rng(cfg.seed)
        n = cfg.resolved_drones()
        self.n = n
        theme = parse_color(cfg.theme)
        names = [s.formation for s in self.tl.segments]
        if "custom" in names and not cfg.custom_formation:
            raise ConfigError("Timeline uses a 'custom' formation but no --custom-formation file was given")

        # ---- portrait (+ caption budget) ---------------------------------------------------
        self.portrait: Optional[PointSet] = None
        self.photo_path = None
        cap_pts = None
        if "portrait" in names or "caption" in names:
            self.photo_path = str(discover_photo(cfg.photo, search_dirs))
            status(f"Photo: {os.path.basename(self.photo_path)}")
            img = load_image(self.photo_path)
            area = (min(0.9, self.half_w * 1.6), min(1.18, self.half_h * 1.32))
            popts = PortraitOptions(cfg.color, cfg.bg, cfg.dark_cut, cfg.invert, cfg.brightness, cfg.contrast,
                                    cfg.detail, cfg.rotate)
            self.portrait = build_portrait(img, n, popts, area, np.random.default_rng(cfg.seed + 11))
            if "caption" in names and cfg.text:
                cap_pts = caption_points(cfg.text, self.portrait, self.half_w)
                if len(self.portrait) + len(cap_pts) > n:
                    budget = max(0, n - len(cap_pts))
                    self.portrait = build_portrait(img, budget, popts, area, np.random.default_rng(cfg.seed + 11))
                    if len(cap_pts) > n:
                        cap_pts = cap_pts[np.sort(rng.choice(len(cap_pts), n, replace=False))]
            if self.portrait.meta.get("note"):
                status(f"[!] {self.portrait.meta['note']}")
            status(f"Portrait: {len(self.portrait)} drones ({self.portrait.meta.get('method')} background, "
                   f"face {'detected' if self.portrait.meta.get('face_detected') else 'estimated'})")
            from .photo import FACE_DETECTOR_NOTE
            if FACE_DETECTOR_NOTE and not self.portrait.meta.get('face_detected'):
                status(f"[i] {FACE_DETECTOR_NOTE}")

        ctx = FormationContext(n=n, rng=rng, half_w=self.half_w, half_h=self.half_h, theme=theme,
                               portrait=self.portrait, caption=cfg.text, caption_points=cap_pts, text=cfg.text,
                               logo_path=cfg.logo, custom_path=cfg.custom_formation, beat=self.tl.beat)
        self.formations = []
        for k, s in enumerate(self.tl.segments):
            if k and s.formation == self.tl.segments[k - 1].formation:
                self.formations.append(self.formations[-1])
            else:
                self.formations.append(make_formation(s.formation, ctx))
        self.chor = Choreographer(self.formations, self.tl, rng)
        q = cfg.preset
        self.fireworks = Fireworks(self.tl.fireworks, np.random.default_rng(cfg.seed + 1), self.half_w,
                                   self.half_h, q.firework_density, cfg.fireworks)
        self.camera = Camera(self.tl.camera)
        self.proj = Projector(width, height, self.U)
        self.phase_hash = hash01(np.arange(n), 0.37) * 6.283
        self.spark_hash = hash01(np.arange(n), 5.1)
        self.spark_pick = hash01(np.arange(n), 9.7) < 0.45
        spacing = self.portrait.spacing if self.portrait is not None and len(self.portrait) else \
            math.sqrt(0.9 * 1.1 / max(n, 1))
        self.sigma = float(np.clip(0.16 * spacing * self.U, 0.5, 1.4))
        self.fw_sigma = float(np.clip(1.0 * self.U / 1080, 0.6, 1.3))
        self.exposure = float(np.clip(math.sqrt(7000 / max(n, 1)) * 1.5, 1.0, 2.2))
        self._renderer = None
        self.status = status

    # ------------------------------------------------------------------------------------------
    @property
    def renderer(self):
        if self._renderer is None:
            from .renderer import Renderer
            from .scene import make_skyline, make_stars, sky_background
            srng = np.random.default_rng(self.cfg.seed + 2)
            bg = sky_background(self.W, self.H, srng)
            stars = make_stars(self.W, self.H, srng, self.cfg.preset.star_density)
            sky = make_skyline(self.W, self.H, srng)
            self._renderer = Renderer(self.W, self.H, self.cfg.preset, bg, stars, sky)
        return self._renderer

    def phase(self, t: float) -> str:
        return self.tl.phase_at(t).name

    def reset(self):
        if self._renderer is not None:
            self._renderer.clear()

    def drone_lights(self, t: float):
        """World-space drone lights at time t: (pos, col, intensity, phase name)."""
        st = self.chor.state(t)
        n = self.n
        if n == 0:
            return st.pos, st.col, st.bri, st.phase
        bri = st.bri * (0.9 + 0.1 * np.sin(6.0 * t + self.phase_hash))
        col = st.col
        if st.energy is not None and st.energy.any():
            col = col + (ELECTRIC - col) * (0.35 * st.energy)[:, None]
        ph = self.tl.phase_at(t)
        if ph.formation == "sphere" and not ph.transitioning:
            bri = bri * (1 + 0.15 * self.tl.beat(t))
        amt = self.tl.window_amount(self.tl.sparkles, t)
        if amt > 0:
            fr = (t * 0.8 + self.spark_hash) % 1.0
            flash = np.maximum(0.0, 1 - fr / 0.05) * amt * self.spark_pick * (st.bri > 0.01)
            if flash.any():
                col = col + (1.0 - col) * flash[:, None]
                bri = bri + 1.1 * flash
        if self.tl.shimmer_after is not None and t > self.tl.shimmer_after and ph.formation in ("portrait", "caption"):
            top = float(st.pos[:, 1].max())
            wy = top + 0.1 - ((t - self.tl.shimmer_after) % 5.5) * 0.42
            bri = bri * (1 + 0.35 * np.exp(-((st.pos[:, 1] - wy) / 0.09) ** 2))
        return st.pos, col, bri, st.phase

    def frame(self, t: float) -> np.ndarray:
        """Render time t. Returns an (H, W, 4) RGBX uint8 array (reused ring buffer)."""
        r = self.renderer
        pose = self.camera.pose(t)
        r.begin()
        r.draw_stars(t, pose.yaw, pose.pitch)
        pos, col, bri, _ = self.drone_lights(t)
        if len(pos):
            sx, sy, k, _ = self.proj.project(pos, pose)
            depth = np.clip(k, 0.55, 1.3)
            inten = bri * depth ** 1.3 * self.exposure
            r.splat(sx, sy, col, inten.astype(np.float32), (self.sigma * depth).astype(np.float32))
        fp, fc, fi = self.fireworks.points(t, self.cfg.preset.firework_streak)
        if len(fp):
            sx, sy, k, _ = self.proj.project(fp, pose)
            r.splat(sx, sy, fc, fi * 2.2, (self.fw_sigma * np.clip(k, 0.5, 1.4)).astype(np.float32))
        fade = sstep(t / self.tl.fade_in) if self.tl.fade_in > 0 else 1.0
        if self.tl.fade_out > 0:
            fade *= sstep((self.duration - t) / self.tl.fade_out)
        return r.compose(pose.yaw, self.fireworks.flash_level(t), fade, t)

    def info(self) -> dict:
        return {
            "drones": self.n, "size": [self.W, self.H], "duration": self.duration,
            "portrait_drones": len(self.portrait) if self.portrait is not None else 0,
            "segments": [s.hold_name for s in self.tl.segments], "fireworks": len(self.fireworks.shells),
        }
