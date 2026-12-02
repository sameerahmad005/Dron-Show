# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""NumPy-only DSP building blocks (no SciPy needed): filters, reverb, envelopes, panning."""
from __future__ import annotations

import math

import numpy as np

_SAW_TABLE = None


def saw_table(size: int = 4096, harmonics: int = 24) -> np.ndarray:
    global _SAW_TABLE
    if _SAW_TABLE is None or len(_SAW_TABLE) != size:
        ph = np.arange(size) / size * 2 * np.pi
        t = np.zeros(size)
        for k in range(1, harmonics + 1):
            t += np.sin(k * ph) / k * (1 - k / (harmonics + 1)) ** 0.5
        _SAW_TABLE = (t / np.abs(t).max()).astype(np.float32)
    return _SAW_TABLE


def osc(freq, n: int, sr: int, kind: str = "sine", phase0: float = 0.0) -> np.ndarray:
    """Oscillator with constant or per-sample frequency (array).

    Phase is accumulated in float64 and wrapped to [0, 1) before the float32 waveform math,
    so long notes stay in tune while the per-sample work stays cheap.
    """
    fa = np.asarray(freq, np.float64)
    if fa.ndim == 0:   # constant pitch: closed-form phase, no cumulative sum
        ph = phase0 + (float(fa) / sr) * np.arange(1, n + 1, dtype=np.float64)
    else:
        ph = phase0 + np.cumsum(np.broadcast_to(fa, (n,))) / sr
    ph -= np.floor(ph)
    if kind == "sine":
        return np.sin(ph.astype(np.float32) * np.float32(2 * np.pi))
    tab = saw_table()
    L = len(tab)                                  # power of two -> wrap with a bit mask
    idx = (ph * L).astype(np.float32)
    i0 = idx.astype(np.int32)
    fr = idx - i0
    i0 &= L - 1
    t0 = tab[i0]
    return t0 + (tab[(i0 + 1) & (L - 1)] - t0) * fr


def lin_env(n: int, points) -> np.ndarray:
    """Piecewise-linear envelope from [(frac, level), ...] with frac in 0..1."""
    xs = np.array([p[0] for p in points]) * max(n - 1, 1)
    ys = np.array([p[1] for p in points])
    return np.interp(np.arange(n), xs, ys).astype(np.float32)


def exp_decay(n: int, sr: int, tau: float) -> np.ndarray:
    return np.exp(-np.arange(n) / (sr * max(tau, 1e-4))).astype(np.float32)


def fade(x: np.ndarray, sr: int, fin: float = 0.01, fout: float = 0.05) -> np.ndarray:
    n = len(x)
    a, b = min(n, int(fin * sr)), min(n, int(fout * sr))
    if a > 0:
        x[:a] *= (np.linspace(0, 1, a) ** 2)[:, None] if x.ndim == 2 else np.linspace(0, 1, a) ** 2
    if b > 0:
        x[n - b:] *= (np.linspace(1, 0, b) ** 2)[:, None] if x.ndim == 2 else np.linspace(1, 0, b) ** 2
    return x


def filt(x: np.ndarray, sr: int, lo: float = None, hi: float = None, order: int = 2) -> np.ndarray:
    """Zero-phase Butterworth-magnitude band filter in the frequency domain."""
    n = len(x)
    if n == 0:
        return x
    N = 1 << int(math.ceil(math.log2(max(n, 2))))
    X = np.fft.rfft(x, N, axis=0)
    f = np.fft.rfftfreq(N, 1 / sr)
    g = np.ones_like(f)
    if hi is not None:
        g *= 1 / np.sqrt(1 + (f / hi) ** (2 * order))
    if lo is not None:
        with np.errstate(divide="ignore"):
            g *= 1 / np.sqrt(1 + (lo / np.maximum(f, 1e-3)) ** (2 * order))
    if X.ndim == 2:
        g = g[:, None]
    return np.fft.irfft(X * g, N, axis=0)[:n].astype(np.float32)


def sweep_filter(x: np.ndarray, sr: int, center, q: float = 2.0, block: int = 2048) -> np.ndarray:
    """Time-varying band-pass (STFT overlap-add). ``center`` is Hz per sample (array) or callable(t)."""
    n = len(x)
    hop = block // 4
    win = np.hanning(block).astype(np.float32)
    pad = np.concatenate([np.zeros(block, np.float32), x.astype(np.float32), np.zeros(block, np.float32)])
    out = np.zeros_like(pad)
    norm = np.zeros_like(pad)
    f = np.fft.rfftfreq(block, 1 / sr)
    cen = center if not callable(center) else None
    for s in range(0, len(pad) - block, hop):
        mid = min(max(s + block // 2 - block, 0), n - 1)
        fc = float(cen[mid]) if cen is not None else float(center(mid / sr))
        bw = fc / q
        g = 1 / (1 + ((f - fc) / (bw / 2)) ** 2)
        seg = np.fft.irfft(np.fft.rfft(pad[s:s + block] * win) * g, block).astype(np.float32)
        out[s:s + block] += seg * win
        norm[s:s + block] += win * win
    return (out / np.maximum(norm, 1e-3))[block:block + n]


def pan(mono: np.ndarray, p) -> np.ndarray:
    """Equal-power pan. p in -1..1 (scalar or per-sample array). Returns (n,2)."""
    a = (np.asarray(p, np.float32) + 1) * (np.pi / 4)
    return np.stack([mono * np.cos(a), mono * np.sin(a)], 1).astype(np.float32)


def to_stereo(x: np.ndarray) -> np.ndarray:
    return x if x.ndim == 2 else np.stack([x, x], 1)


def reverb(x: np.ndarray, sr: int, decay: float = 2.2, wet: float = 0.3, rng=None, bright: float = 5000) -> np.ndarray:
    """Convolution reverb with a synthetic, decorrelated stereo impulse response."""
    rng = rng or np.random.default_rng(1)
    x = to_stereo(x)
    n_ir = int(sr * decay)
    if n_ir < 16 or len(x) == 0:
        return x
    t = np.arange(n_ir) / sr
    env = np.exp(-t * 6.9 / decay)
    ir = rng.normal(0, 1, (n_ir, 2)) * env[:, None]
    ir[: int(0.012 * sr)] *= np.linspace(0, 1, int(0.012 * sr))[:, None]
    ir = filt(ir.astype(np.float32), sr, hi=bright, order=1)
    ir /= np.sqrt((ir ** 2).sum(0, keepdims=True)) + 1e-9
    n = len(x) + n_ir
    N = 1 << int(math.ceil(math.log2(n)))
    Y = np.fft.irfft(np.fft.rfft(x, N, axis=0) * np.fft.rfft(ir, N, axis=0), N, axis=0)[:n]
    out = np.zeros((n, 2), np.float32)
    out[: len(x)] += x * (1 - wet * 0.5)
    out += Y.astype(np.float32) * wet
    return out


def add_at(bus: np.ndarray, sig: np.ndarray, start: int):
    """Mix ``sig`` into ``bus`` at sample ``start`` (clipped to bus bounds)."""
    if start >= len(bus) or len(sig) == 0:
        return
    s0 = max(start, 0)
    off = s0 - start
    e = min(len(bus), start + len(sig))
    if e > s0:
        bus[s0:e] += sig[off:off + (e - s0)]


def note_hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)
