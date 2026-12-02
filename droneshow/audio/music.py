# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Original procedural cinematic score that follows the show's intensity curve.

A minor, i-VI-III-VII progression (Am-F-C-G) with pad, sub bass, plucked arpeggio and
percussion layers that enter as the show builds, resolving to A major for the reveal.
Tempo comes from the timeline (default 96 BPM) so light pulses land on the beat.
"""
from __future__ import annotations

from typing import Callable

import numpy as np

from .dsp import exp_decay, filt, note_hz, osc, reverb

PROG = [  # (root midi, chord tones)
    (57, (57, 60, 64)),   # Am
    (53, (53, 57, 60)),   # F
    (48, (48, 52, 55)),   # C
    (55, (55, 59, 62)),   # G
]
RESOLVE = (57, (57, 61, 64))  # A major


def score(duration: float, sr: int, bpm: float, intensity: Callable[[float], float],
          resolve_at: float = None, rng=None) -> np.ndarray:
    rng = rng or np.random.default_rng(3)
    n = int(round(duration * sr))
    t = np.arange(n) / sr
    beat = 60.0 / bpm
    bar = beat * 4
    inten = np.array([intensity(x) for x in np.arange(0, duration + 0.5, 0.05)], np.float32)
    I = np.interp(t, np.arange(len(inten)) * 0.05, inten).astype(np.float32)

    pad = np.zeros(n, np.float32)
    bass = np.zeros(n, np.float32)
    arp = np.zeros(n, np.float32)
    drums = np.zeros(n, np.float32)
    n_bars = int(np.ceil(duration / bar)) + 1
    for b in range(n_bars):
        t0 = b * bar
        if t0 >= duration:
            break
        resolved = resolve_at is not None and t0 >= resolve_at - 1e-6
        root, tones = RESOLVE if resolved else PROG[b % 4]
        s0 = int(t0 * sr)
        L = min(int((bar + 0.6) * sr), n - s0)  # slight overlap for legato
        if L <= 0:
            continue
        tt = np.arange(L) / sr
        env = np.minimum(1, tt / 0.6) * np.minimum(1, (L / sr - tt) / 0.6)
        chord = np.zeros(L, np.float32)
        for m in tones + (tones[0] + 12,):
            for det in (-0.07, 0.0, 0.07):
                chord += osc(note_hz(m + det), L, sr, "saw", rng.random())
        pad[s0:s0 + L] += chord * env * 0.05
        # sub bass: root, pulsing on eighths when intense
        bf = note_hz(root - 24)
        bs = osc(bf, L, sr) + 0.3 * osc(bf * 2, L, sr)
        pulse = 0.55 + 0.45 * np.abs(np.sin(np.pi * tt / (beat / 2)))
        bass[s0:s0 + L] += bs * env * pulse * 0.22
        # arpeggio: 16ths over chord tones (2 octaves up)
        step = beat / 4
        seq = [tones[0], tones[1], tones[2], tones[1] + 12, tones[2] + 12, tones[1] + 12, tones[2], tones[1]]
        for k in range(16):
            ts = t0 + k * step
            if ts >= duration:
                break
            si = int(ts * sr)
            Ln = min(int(0.35 * sr), n - si)
            if Ln <= 0:
                continue
            f = note_hz(seq[k % 8] + 12)
            tn = np.arange(Ln) / sr
            pl = (np.sin(2 * np.pi * f * tn) + 0.35 * np.sin(4 * np.pi * f * tn)) * np.exp(-tn / 0.12)
            arp[si:si + Ln] += pl.astype(np.float32) * 0.09
        # drums: kick on 1 & 3, clap on 2 & 4
        for k in range(4):
            ts = t0 + k * beat
            si = int(ts * sr)
            if si >= n:
                break
            if k in (0, 2):
                Ln = min(int(0.4 * sr), n - si)
                tn = np.arange(Ln) / sr
                kick = np.sin(2 * np.pi * np.cumsum(45 + 90 * np.exp(-tn * 30)) / sr) * np.exp(-tn / 0.16)
                drums[si:si + Ln] += kick.astype(np.float32) * 0.5
            else:
                Ln = min(int(0.2 * sr), n - si)
                cl = rng.normal(0, 1, Ln).astype(np.float32) * exp_decay(Ln, sr, 0.04)
                drums[si:si + Ln] += filt(cl, sr, 900, 6000) * 0.18
    pad_dark = filt(pad, sr, hi=700)
    pad_bright = filt(pad, sr, hi=2600)
    padmix = pad_dark * (1 - I) + pad_bright * I
    arp_g = np.clip((I - 0.35) / 0.3, 0, 1)
    drum_g = np.clip((I - 0.55) / 0.25, 0, 1)
    bass_g = np.clip((I - 0.2) / 0.3, 0, 1)
    mono_dry = padmix * (0.5 + 0.5 * I) + bass * bass_g + drums * drum_g
    st = np.stack([mono_dry, mono_dry], 1)
    arp_st = np.stack([arp * arp_g, np.roll(arp * arp_g, int(beat * 0.75 * sr))], 1) * 0.8
    wet = reverb(np.stack([padmix, padmix], 1) * 0.6 + arp_st, sr, 3.2, 0.45, rng)[:n]
    out = st + wet
    # global fades
    fi, fo = int(2.0 * sr), int(min(2.0, duration * 0.15) * sr)
    out[:fi] *= np.linspace(0, 1, min(fi, n))[:, None] ** 2
    out[n - fo:] *= np.linspace(1, 0, fo)[:, None] ** 1.5
    peak = np.abs(out).max()
    return (out / peak * 0.8).astype(np.float32) if peak > 0 else out.astype(np.float32)
