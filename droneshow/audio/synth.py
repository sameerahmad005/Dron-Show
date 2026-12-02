# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Original, procedurally synthesised sound effects.

Every sound here is generated from oscillators and noise at run time - no sampled or
third-party audio is bundled, so all output is an original work of this program.
Each generator returns stereo float32 ``(n, 2)`` with peaks around 0.5-0.9.
"""
from __future__ import annotations

import numpy as np

from .dsp import exp_decay, filt, lin_env, osc, pan, reverb, sweep_filter, to_stereo


def _n(dur, sr):
    return max(1, int(dur * sr))


def startup(sr, rng, dur=1.4):
    """Electric motors spinning up + a confirmation chirp."""
    n = _n(dur, sr)
    t = np.arange(n) / sr
    f = 35 * (6.5 ** np.clip(t / (dur * 0.8), 0, 1))
    m = 0.5 * osc(f, n, sr, "saw") + 0.3 * osc(f * 2.01, n, sr, "saw") + 0.2 * osc(f * 3.98, n, sr)
    m = filt(m, sr, hi=2500) * lin_env(n, [(0, 0), (0.15, 0.6), (0.85, 0.8), (1, 0)])
    chirp_n = int(0.18 * sr)
    ch = osc(np.linspace(1800, 2600, chirp_n), chirp_n, sr) * exp_decay(chirp_n, sr, 0.05)
    m[n - chirp_n - int(0.1 * sr): n - int(0.1 * sr)] += 0.35 * ch
    return reverb(pan(m * 0.7, 0.0), sr, 1.2, 0.2, rng)


def _rotor_voice(f0, n, sr, rng):
    vib = 1 + 0.006 * np.sin(2 * np.pi * rng.uniform(3, 7) * np.arange(n) / sr + rng.uniform(0, 6))
    f = f0 * vib
    v = osc(f, n, sr, "saw") * 0.6 + osc(f * 2, n, sr) * 0.25 + osc(f * 3.01, n, sr) * 0.15
    am = 1 + 0.3 * np.sin(2 * np.pi * f0 / 4 * np.arange(n) / sr)
    return v * am


def takeoff(sr, rng, dur=4.0, voices=24):
    """Swarm lifting off: many rotor voices staggered in, crescendo, panned across the field."""
    n = _n(dur, sr)
    out = np.zeros((n, 2), np.float32)
    t = np.arange(n) / sr
    for _ in range(voices):
        f0 = rng.uniform(140, 260)
        st = rng.uniform(0, dur * 0.5)
        rise = np.clip((t - st) / (dur * 0.35), 0, 1)
        f = f0 * (0.55 + 0.45 * rise)
        v = (osc(f, n, sr, "saw") * 0.6 + osc(f * 2, n, sr) * 0.3) * rise ** 1.5
        out += pan(v, rng.uniform(-0.9, 0.9)) / voices
    hiss = filt(rng.normal(0, 1, n).astype(np.float32), sr, 800, 6000) * 0.15 * lin_env(n, [(0, 0), (0.6, 1), (1, 0.7)])
    out += pan(hiss, 0.0)
    out = filt(out, sr, 60, 5000)
    out *= lin_env(n, [(0, 0), (0.7, 1), (1, 0.8)])[:, None]
    return out * 2.2


def loop_to(chunk: np.ndarray, n: int, sr: int, xfade: float = 0.25) -> np.ndarray:
    """Tile a chunk seamlessly (equal-power crossfade between repeats) to n samples."""
    xf = min(int(xfade * sr), len(chunk) // 3)
    body = chunk[:-xf].copy() if xf else chunk.copy()
    if xf:
        a = np.sin(np.linspace(0, np.pi / 2, xf))[:, None]
        body[:xf] = body[:xf] * a + chunk[-xf:] * np.cos(np.linspace(0, np.pi / 2, xf))[:, None]
    reps = int(np.ceil(n / len(body)))
    return np.tile(body, (reps, 1))[:n]


def buzz(sr, rng, dur=10.0, voices=32, level=None):
    """'Thousands of drones' bed: detuned rotor partials + band-limited prop wash noise.
    Synthesised as a 4 s seamless loop (cheap) and shaped by the activity ``level`` curve."""
    n_total = _n(dur, sr)
    n = min(n_total, _n(4.25, sr))
    out = np.zeros((n, 2), np.float32)
    for _ in range(voices):
        out += pan(_rotor_voice(rng.uniform(150, 290), n, sr, rng) * rng.uniform(0.5, 1.0), rng.uniform(-1, 1))
    out /= voices ** 0.75
    wash = rng.normal(0, 1, (n, 2)).astype(np.float32)
    wash = filt(wash, sr, 180, 2400) * 0.35
    out = filt(out, sr, 90, 3800) + wash
    out = loop_to(out, n_total, sr) if n_total > n else out
    if level is not None:
        out = out * level[:n_total, None]
    return out * 0.6


def riser(sr, rng, dur=4.0):
    """Cinematic riser: sweeping noise + gliding tones that peak at the end."""
    n = _n(dur, sr)
    t = np.arange(n) / sr
    u = t / dur
    noise = rng.normal(0, 1, n).astype(np.float32)
    sw = sweep_filter(noise, sr, 300 * (20 ** u), q=1.5)
    tones = osc(110 * 2 ** (2 * u), n, sr, "saw") * 0.3 + osc(220 * 2 ** (2 * u) * 1.003, n, sr) * 0.3
    sig = sw * 0.8 + filt(tones, sr, hi=3000)
    env = u ** 2.2
    st = np.stack([sig * env * (1 - 0.3 * np.sin(5 * t)), sig * env * (1 - 0.3 * np.cos(5 * t))], 1)
    return reverb(st.astype(np.float32), sr, 2.0, 0.35, rng) * 0.9


def wind(sr, rng, dur=6.0, swirl_hz=0.3):
    """Swirling wind: noise through a slowly moving resonant filter with an orbiting pan."""
    n = _n(dur, sr)
    t = np.arange(n) / sr
    noise = filt(rng.normal(0, 1, n).astype(np.float32), sr, 80, 4000)
    center = 450 + 300 * np.sin(2 * np.pi * 0.23 * t) + 180 * np.sin(2 * np.pi * 0.61 * t + 1)
    body = sweep_filter(noise, sr, center, q=1.2)
    howl = sweep_filter(noise, sr, center * 2.2, q=6.0) * 0.5
    sig = (body + howl) * lin_env(n, [(0, 0), (0.2, 1), (0.85, 1), (1, 0)])
    return pan(sig * 1.1, 0.75 * np.sin(2 * np.pi * swirl_hz * t))


def impact(sr, rng, dur=3.5, size=1.0):
    """Deep cinematic hit: sub drop + noise slam + long tail."""
    n = _n(dur, sr)
    t = np.arange(n) / sr
    sub = osc(30 + 55 * np.exp(-t * 6), n, sr) * exp_decay(n, sr, 0.9 * size)
    slam = filt(rng.normal(0, 1, n).astype(np.float32), sr, 40, 1400) * exp_decay(n, sr, 0.12)
    body = osc(55, n, sr, "saw") * exp_decay(n, sr, 0.5) * 0.25
    sig = sub * 0.9 + slam * 0.6 + filt(body, sr, hi=400)
    return reverb(pan(sig, 0.0), sr, 3.0, 0.35, rng) * 0.95


def transform(sr, rng, dur=4.0):
    """Electrical / futuristic morph: FM sweep, ring-modulated shimmer and crackling zaps."""
    n = _n(dur, sr)
    t = np.arange(n) / sr
    u = t / dur
    car = 300 + 900 * u
    mod = osc(car * 1.414, n, sr) * (2 + 6 * np.sin(np.pi * u))
    fm = np.sin(2 * np.pi * np.cumsum(car * (1 + 0.02 * mod)) / sr).astype(np.float32)
    ring = osc(1500 + 500 * np.sin(2 * np.pi * 0.7 * t), n, sr) * osc(37, n, sr)
    zaps = np.zeros(n, np.float32)
    for _ in range(int(dur * 9)):
        s = rng.integers(0, max(1, n - 4000))
        L = rng.integers(400, 3500)
        z = rng.normal(0, 1, L).astype(np.float32) * exp_decay(L, sr, 0.008) * (rng.random(L) < 0.3)
        zaps[s:s + L] += z * rng.uniform(0.2, 0.7)
    zaps = filt(zaps, sr, 2000, 9000)
    sig = fm * 0.35 + ring * 0.15 + zaps * 0.5
    sig *= np.sin(np.pi * u) ** 0.7
    st = np.stack([sig, np.roll(sig, int(0.011 * sr))], 1)
    return reverb(st, sr, 1.8, 0.3, rng) * 0.9


def sparkle(sr, rng, dur=3.0, density=18.0):
    """Glittering pings (high sine bells with fast decay) scattered across the stereo field."""
    n = _n(dur, sr)
    out = np.zeros((n, 2), np.float32)
    L = int(0.25 * sr)
    tt = np.arange(L) / sr
    for _ in range(int(dur * density)):
        s = int(rng.uniform(0, max(dur - 0.05, 0.01)) * sr)
        f = rng.uniform(2200, 7500)
        ping = (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * f * 2.76 * tt)) * np.exp(-tt / rng.uniform(0.03, 0.12))
        seg = pan(ping.astype(np.float32) * rng.uniform(0.15, 0.4), rng.uniform(-1, 1))
        e = min(n, s + L)
        out[s:e] += seg[: e - s]
    out *= lin_env(n, [(0, 0), (0.1, 1), (0.85, 1), (1, 0)])[:, None]
    return reverb(out, sr, 2.2, 0.45, rng)


def whoosh(sr, rng, dur=0.9, direction=1.0):
    n = _n(dur, sr)
    t = np.arange(n) / sr
    u = t / dur
    sig = sweep_filter(rng.normal(0, 1, n).astype(np.float32), sr, 400 + 2200 * np.sin(np.pi * u), q=1.4)
    sig *= np.sin(np.pi * u) ** 2
    return pan(sig * 0.7, direction * (2 * u - 1) * 0.8)


def firework_launch(sr, rng, dur=1.2, pan_pos=0.0):
    """Rising whistle with hiss."""
    n = _n(dur, sr)
    t = np.arange(n) / sr
    u = t / dur
    wh = osc(1100 + 1500 * u ** 0.8 + 40 * np.sin(2 * np.pi * 9 * t), n, sr) * 0.25
    hiss = filt(rng.normal(0, 1, n).astype(np.float32), sr, 2500, 9000) * 0.2
    sig = (wh + hiss) * lin_env(n, [(0, 0), (0.1, 1), (0.9, 0.8), (1, 0)])
    return pan(sig, pan_pos)


def firework_burst(sr, rng, style="peony", pan_pos=0.0, distance=1.0):
    """Explosion: thump + noise boom; crackle/strobe styles add sparkling crackles."""
    dur = 3.2
    n = _n(dur, sr)
    t = np.arange(n) / sr
    boom = filt(rng.normal(0, 1, n).astype(np.float32), sr, 30, 900 / distance) * exp_decay(n, sr, 0.35)
    thump = osc(45 + 40 * np.exp(-t * 20), n, sr) * exp_decay(n, sr, 0.25)
    sig = boom * 0.8 + thump * 0.7
    if style in ("crackle", "strobe", "willow", "chrysanthemum"):
        cr = np.zeros(n, np.float32)
        k = int(250 if style == "crackle" else 120)
        for _ in range(k):
            s = int(rng.uniform(0.25, 2.6) * sr)
            L = int(0.004 * sr)
            if s + L < n:
                cr[s:s + L] += rng.normal(0, 1, L).astype(np.float32) * rng.uniform(0.2, 0.8)
        sig += filt(cr, sr, 1500, 8000) * 0.6
    st = pan(sig, pan_pos * 0.8)
    return reverb(st, sr, 2.8, 0.45, rng) * (0.9 / distance)


def ambience(sr, rng, dur=30.0):
    """Night atmosphere: crickets, soft wind and a far-off city rumble (8 s seamless loop)."""
    n_total = _n(dur, sr)
    if n_total > _n(8.5, sr):
        return loop_to(ambience(sr, rng, 8.5), n_total, sr, 0.5)
    n = n_total
    t = np.arange(n) / sr
    out = np.zeros((n, 2), np.float32)
    for _ in range(5):  # crickets: 3-pulse chirps
        f = rng.uniform(4000, 4800)
        rate = rng.uniform(0.6, 1.1)
        ph = rng.uniform(0, 1)
        cyc = (t * rate + ph) % 1.0
        pulse = ((cyc < 0.12) * (np.sin(2 * np.pi * 25 * t) > 0.2)).astype(np.float32)
        pulse = filt(pulse, sr, hi=300)
        out += pan(osc(f, n, sr) * pulse * rng.uniform(0.02, 0.05), rng.uniform(-0.9, 0.9))
    w = filt(rng.normal(0, 1, (n, 2)).astype(np.float32), sr, 60, 500)
    w *= (0.6 + 0.4 * np.sin(2 * np.pi * 0.07 * t + 1))[:, None] * 0.12
    city = filt(rng.normal(0, 1, (n, 2)).astype(np.float32), sr, 25, 160) * 0.18
    return (out + w + city) * 1.0


def applause(sr, rng, dur=6.0):
    """Crowd applause: a Poisson stream of individual band-limited claps."""
    n = _n(dur, sr)
    imp = np.zeros((n, 2), np.float32)
    dens = lin_env(n, [(0, 0.1), (0.25, 1), (0.8, 0.8), (1, 0)])
    k = int(dur * 220)
    pos = rng.integers(0, n, k)
    keep = rng.random(k) < dens[pos]
    pos = pos[keep]
    ch = rng.integers(0, 2, len(pos))
    np.add.at(imp, (pos, ch), rng.uniform(0.3, 1.0, len(pos)).astype(np.float32))
    L = int(0.012 * sr)
    clap = rng.normal(0, 1, L).astype(np.float32) * exp_decay(L, sr, 0.003)
    N = 1 << int(np.ceil(np.log2(n + L)))
    out = np.fft.irfft(np.fft.rfft(imp, N, axis=0) * np.fft.rfft(clap, N)[:, None], N, axis=0)[:n]
    out = filt(out.astype(np.float32), sr, 700, 5000)
    out = out + 0.25 * out[:, ::-1]
    return reverb(out * 0.8, sr, 1.6, 0.3, rng)


def reveal(sr, rng, dur=5.0):
    """Final reveal: impact plus a bright swelling major chord with shimmer."""
    n = _n(dur, sr)
    hit = impact(sr, rng, dur=dur, size=1.3)[:n]
    t = np.arange(n) / sr
    chord = np.zeros(n, np.float32)
    for m in (57, 61, 64, 69, 71, 76):  # A major add9 voicing
        f = 440 * 2 ** ((m - 69) / 12)
        chord += osc(f, n, sr, "saw") * 0.12 + osc(f * 2.0, n, sr) * 0.05
    chord = filt(chord, sr, hi=3500) * lin_env(n, [(0, 0), (0.08, 1), (0.6, 0.8), (1, 0)])
    shimmer = osc(1760 + 6 * np.sin(2 * np.pi * 5 * t), n, sr) * 0.05 * lin_env(n, [(0, 0), (0.2, 1), (1, 0)])
    st = reverb(to_stereo(chord + shimmer), sr, 3.5, 0.5, rng)[:n]
    return hit + st * 0.8


GENERATORS = {
    "startup": startup, "takeoff": takeoff, "buzz": buzz, "riser": riser, "wind": wind,
    "impact": impact, "transform": transform, "sparkle": sparkle, "whoosh": whoosh,
    "firework_launch": firework_launch, "firework_burst": firework_burst, "ambience": ambience,
    "applause": applause, "reveal": reveal,
}
