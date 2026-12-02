# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Interactive window (pygame). The show clock is wall-clock based (not frame-count based),
so slow frames never let visuals drift away from the soundtrack."""
from __future__ import annotations

import os
import threading
import time
from typing import Callable, Optional

from .about import APP_NAME, COPYRIGHT, VERSION

HELP = "SPACE pause | R restart | F fullscreen | S screenshot | M mute | +/- volume | ESC quit"


class PlaybackClock:
    def __init__(self, time_fn: Callable[[], float] = time.perf_counter):
        self.fn = time_fn
        self.t0 = self.fn()
        self.paused_at: Optional[float] = None

    def now(self) -> float:
        if self.paused_at is not None:
            return self.paused_at
        return self.fn() - self.t0

    @property
    def paused(self) -> bool:
        return self.paused_at is not None

    def pause(self):
        if self.paused_at is None:
            self.paused_at = self.now()

    def resume(self):
        if self.paused_at is not None:
            self.t0 = self.fn() - self.paused_at
            self.paused_at = None

    def toggle(self) -> bool:
        (self.resume if self.paused else self.pause)()
        return self.paused

    def restart(self):
        self.t0 = self.fn()
        if self.paused_at is not None:
            self.paused_at = 0.0

    def seek(self, t: float):
        if self.paused_at is not None:
            self.paused_at = t
        else:
            self.t0 = self.fn() - t


class AdaptiveQuality:
    """Steps rendering cost down when frames are slow, and back up when there is headroom."""
    LEVELS = 4

    def __init__(self, target_fps: float = 60.0, window: int = 30):
        self.budget = 1.0 / target_fps
        self.window = window
        self.samples = []
        self.level = 0

    def update(self, frame_seconds: float) -> Optional[int]:
        self.samples.append(frame_seconds)
        if len(self.samples) < self.window:
            return None
        avg = sum(self.samples) / len(self.samples)
        self.samples.clear()
        if avg > self.budget * 1.15 and self.level < self.LEVELS - 1:
            self.level += 1
            return self.level
        if avg < self.budget * 0.6 and self.level > 0:
            self.level -= 1
            return self.level
        return None

    @staticmethod
    def apply(renderer, base_quality, level: int):
        renderer.full_up = base_quality.bloom_full_res_upscale and level < 1
        renderer.set_taps(base_quality.taps if level < 2 else min(base_quality.taps, 9) if level < 3 else 1)
        renderer.bloom_levels = base_quality.bloom_levels if level < 3 else min(1, base_quality.bloom_levels)


_CANCELLED = object()


def _prepare_soundtrack(screen, show, audio_engine, audio_plan, status):
    """Render (or load from cache) the soundtrack before the show starts, with a progress screen.

    Returns the stems, None if rendering failed (show continues silently) or _CANCELLED if the
    window was closed while waiting.
    """
    import pygame as pg
    box = {"p": 0.0}

    def work():
        try:
            box["stems"] = audio_engine.cached_stems(show.tl, audio_plan, progress=lambda p: box.__setitem__("p", p))
        except Exception as e:  # never let sound problems stop the show
            box["error"] = e

    th = threading.Thread(target=work, daemon=True)
    th.start()
    th.join(0.25)                       # cached soundtracks are ready immediately: no flash
    if th.is_alive():
        status("Preparing soundtrack...")
        W, H = screen.get_size()
        pg.font.init()
        font = pg.font.Font(None, max(22, H // 26))
        small = pg.font.Font(None, max(16, H // 42))
        clock = pg.time.Clock()
        while th.is_alive():
            for e in pg.event.get():
                if e.type == pg.QUIT or (e.type == pg.KEYDOWN and e.key == pg.K_ESCAPE):
                    return _CANCELLED
            screen.fill((3, 5, 12))
            bw, bh = int(W * 0.5), max(6, H // 120)
            x0, y0 = (W - bw) // 2, int(H * 0.52)
            label = font.render("Preparing soundtrack", True, (230, 236, 255))
            screen.blit(label, label.get_rect(center=(W // 2, y0 - bh * 4)))
            pg.draw.rect(screen, (27, 39, 71), (x0, y0, bw, bh), border_radius=bh // 2)
            pg.draw.rect(screen, (77, 163, 255), (x0, y0, max(bh, int(bw * box["p"])), bh), border_radius=bh // 2)
            hint = small.render(f"{int(box['p'] * 100)}%  -  only on the first run, then it is cached", True, (154, 166, 200))
            screen.blit(hint, hint.get_rect(center=(W // 2, y0 + bh * 5)))
            pg.display.flip()
            clock.tick(30)
    if "error" in box:
        status(f"[!] Soundtrack failed, continuing without sound: {box['error']}")
        return None
    return box.get("stems")


def run_live(show, audio_engine=None, audio_plan=None, loop: bool = False, screenshot_dir: str = ".",
             status: Callable[[str], None] = print, target_fps: int = 60,
             loop_after: Optional[float] = None):
    import pygame as pg
    pg.display.init()
    W, H = show.W, show.H
    screen = pg.display.set_mode((W, H), pg.SCALED | pg.RESIZABLE)
    pg.display.set_caption(f"{APP_NAME} v{VERSION}  -  {COPYRIGHT}  -  {HELP}")
    clock = pg.time.Clock()
    pc = PlaybackClock()
    r = show.renderer
    r.set_decay(show.cfg.preset.trail_decay, target_fps)
    adapt = AdaptiveQuality(target_fps)

    live = None
    stems = None
    if audio_engine is not None:
        from .audio.live import LiveAudio
        live = LiveAudio(audio_engine.sr)
        if live.ok:
            a = audio_engine.cfg
            live.set_volumes(a.master_volume, a.music_volume, a.effects_volume)
            if a.mute:
                live.toggle_mute()
            stems = _prepare_soundtrack(screen, show, audio_engine, audio_plan, status)
            if stems is _CANCELLED:
                live.stop()
                return
            if stems is None:
                live = None
        else:
            status(f"[!] Sound disabled: {getattr(live, 'error', 'no audio device')}")
            live = None

    # picture and sound start together at t = 0
    audio_started = False
    if live and stems is not None:
        live.load(stems, audio_engine.sr)       # convert to mixer sounds first, then start both
    pc.restart()
    if live and stems is not None:
        live.play(0.0)
        audio_started = True

    shot = 0
    while True:
        f0 = time.perf_counter()
        for e in pg.event.get():
            if e.type == pg.QUIT or (e.type == pg.KEYDOWN and e.key == pg.K_ESCAPE):
                if live:
                    live.stop()
                return
            if e.type != pg.KEYDOWN:
                continue
            if e.key == pg.K_SPACE:
                if pc.toggle():
                    live and live.pause()
                else:
                    live and live.resume()
            elif e.key == pg.K_r:
                pc.restart()
                show.reset()
                if live and audio_started:
                    live.play(0.0)
                    if pc.paused:
                        live.pause()
            elif e.key == pg.K_f:
                pg.display.toggle_fullscreen()
            elif e.key == pg.K_s:
                os.makedirs(screenshot_dir, exist_ok=True)
                name = os.path.join(screenshot_dir, f"screenshot_{shot:02d}.png")
                pg.image.save(screen, name)
                shot += 1
                status(f"saved {name}")
            elif e.key == pg.K_m and live:
                status("muted" if live.toggle_mute() else "unmuted")
            elif e.key in (pg.K_EQUALS, pg.K_PLUS, pg.K_KP_PLUS, pg.K_MINUS, pg.K_KP_MINUS) and live:
                d = 0.1 if e.key in (pg.K_EQUALS, pg.K_PLUS, pg.K_KP_PLUS) else -0.1
                live.set_volumes(min(1.0, max(0.0, live.master + d)), live.music_vol, live.fx_vol)
                status(f"master volume {live.master:.1f}")
        t = pc.now()
        end = loop_after if (loop and loop_after and loop_after > 0) else show.duration
        if t >= end:
            if loop:
                pc.restart()
                show.reset()
                t = 0.0
                if live and audio_started:
                    live.play(0.0)
            else:
                t = min(t, show.duration - 1e-3)
                if not pc.paused:
                    pc.pause()
        frame = show.frame(min(t, show.duration - 1e-3))
        screen.blit(r.surface_for(frame), (0, 0))
        pg.display.flip()
        lvl = adapt.update(time.perf_counter() - f0)
        if lvl is not None:
            AdaptiveQuality.apply(r, show.cfg.preset, lvl)
        clock.tick(target_fps)
