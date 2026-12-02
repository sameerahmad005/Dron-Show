# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Live playback through ``pygame.mixer``.

Evaluation: triggering every cue as its own ``pygame.mixer.Sound`` on free ``Channel``s works,
but cue timing then depends on frame timing (jitter of a frame or more) and the mixer's channel
pool. Instead the engine pre-renders sample-accurate *stems* and plays each on a dedicated
``Channel`` - music on one, effects/ambience on another, previews on a third - which gives
independent volume control, pause/resume, restart, and stays locked to the show clock.
"""
from __future__ import annotations

import logging
from typing import Dict, Optional

import numpy as np

from ..errors import AudioError

log = logging.getLogger("droneshow.audio")


class LiveAudio:
    MUSIC, EFFECTS, PREVIEW = 0, 1, 2

    def __init__(self, sr: int = 44100):
        self.sr = sr
        self.ok = False
        self.ch = {}
        self.sounds: Dict[int, object] = {}
        self.master, self.music_vol, self.fx_vol = 0.9, 0.7, 0.85
        self.muted = False
        try:
            import pygame as pg
            self.pg = pg
            if not pg.mixer.get_init():
                pg.mixer.init(frequency=sr, size=-16, channels=2, buffer=1024)
            freq, _, chans = pg.mixer.get_init()
            if chans != 2:
                raise AudioError("stereo output unavailable")
            self.sr = freq
            pg.mixer.set_num_channels(8)
            self.ch = {k: pg.mixer.Channel(k) for k in (self.MUSIC, self.EFFECTS, self.PREVIEW)}
            self.ok = True
        except Exception as e:  # no audio device, driver errors, missing SDL_mixer ...
            log.warning("audio disabled: %s", e)
            self.error = str(e)

    def _sound(self, data: np.ndarray, sr: int):
        if sr != self.sr:
            from .audio_io import _resample
            data = _resample(data, sr, self.sr)
        pcm = np.ascontiguousarray((np.clip(data, -1, 1) * 32767).astype(np.int16))
        return self.pg.sndarray.make_sound(pcm)

    def load(self, stems: Dict[str, np.ndarray], sr: int):
        if not self.ok:
            return
        self.sounds[self.MUSIC] = self._sound(stems["music"], sr)
        self.sounds[self.EFFECTS] = self._sound(stems["effects"], sr)
        self.apply_volume()

    def set_volumes(self, master: float, music: float, effects: float):
        self.master, self.music_vol, self.fx_vol = master, music, effects
        self.apply_volume()

    def apply_volume(self):
        if not self.ok:
            return
        m = 0.0 if self.muted else self.master
        self.ch[self.MUSIC].set_volume(m * self.music_vol)
        self.ch[self.EFFECTS].set_volume(m * self.fx_vol)
        self.ch[self.PREVIEW].set_volume(m)

    def play(self, offset: float = 0.0):
        if not self.ok or not self.sounds:
            return
        for k in (self.MUSIC, self.EFFECTS):
            snd = self.sounds[k]
            if offset > 0:  # seek by playing a slice
                arr = self.pg.sndarray.array(snd)[int(offset * self.sr):]
                snd = self.pg.sndarray.make_sound(np.ascontiguousarray(arr))
            self.ch[k].play(snd, fade_ms=40)
        self.apply_volume()

    def pause(self):
        if self.ok:
            for k in (self.MUSIC, self.EFFECTS):
                self.ch[k].pause()

    def resume(self):
        if self.ok:
            for k in (self.MUSIC, self.EFFECTS):
                self.ch[k].unpause()

    def stop(self, fade_ms: int = 250):
        if self.ok:
            for c in self.ch.values():
                c.fadeout(fade_ms)

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        self.apply_volume()
        return self.muted

    def preview(self, data: np.ndarray, sr: int) -> Optional[float]:
        if not self.ok:
            return None
        self.ch[self.PREVIEW].play(self._sound(data, sr))
        return len(data) / sr
