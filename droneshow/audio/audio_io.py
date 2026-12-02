# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Audio file I/O. WAV is handled natively; MP3/OGG/FLAC/M4A are decoded through FFmpeg."""
from __future__ import annotations

import os
import subprocess
import wave

import numpy as np

from ..errors import AudioError

SUPPORTED_AUDIO = (".wav", ".mp3", ".ogg", ".flac", ".m4a")


def write_wav(path: str, data: np.ndarray, sr: int):
    x = data if data.ndim == 2 else np.stack([data, data], 1)
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def _resample(x: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    if sr_in == sr_out or len(x) == 0:
        return x
    n_out = int(round(len(x) * sr_out / sr_in))
    src = np.linspace(0, len(x) - 1, n_out)
    return np.stack([np.interp(src, np.arange(len(x)), x[:, c]) for c in range(x.shape[1])], 1).astype(np.float32)


def _read_wav(path: str, sr: int) -> np.ndarray:
    with wave.open(path, "rb") as w:
        ch, sw, fr, nf = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(nf)
    if sw == 1:
        x = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128) / 128
    elif sw == 2:
        x = np.frombuffer(raw, "<i2").astype(np.float32) / 32768
    elif sw == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        v = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float32) / (1 << 23)
    elif sw == 4:
        x = np.frombuffer(raw, "<i4").astype(np.float32) / 2 ** 31
    else:
        raise AudioError(f"Unsupported WAV sample width {sw}")
    x = x.reshape(-1, ch)
    x = np.repeat(x, 2, 1) if ch == 1 else x[:, :2]
    return _resample(x, fr, sr)


def read_audio(path: str, sr: int, ffmpeg: str = None) -> np.ndarray:
    """Load an audio file as stereo float32 at ``sr``. Raises AudioError with a clear message."""
    if not path or not os.path.isfile(path):
        raise AudioError(f"Audio file not found: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_AUDIO:
        raise AudioError(f"Unsupported audio format {ext!r}. Use WAV, MP3 or OGG.")
    if ext == ".wav":
        try:
            return _read_wav(path, sr)
        except (wave.Error, EOFError) as e:
            if not ffmpeg:
                raise AudioError(f"Cannot read WAV {os.path.basename(path)}: {e}") from e
    if not ffmpeg:
        from ..export import find_ffmpeg
        ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise AudioError(f"Decoding {ext} needs FFmpeg (pip install imageio-ffmpeg). Or use a WAV file.")
    try:
        r = subprocess.run([ffmpeg, "-v", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"],
                           capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AudioError(f"FFmpeg failed to decode {os.path.basename(path)}: {e}") from e
    if r.returncode != 0 or not r.stdout:
        raise AudioError(f"Cannot decode {os.path.basename(path)}: {r.stderr.decode(errors='replace').strip()[:200]}")
    return np.frombuffer(r.stdout, "<f4").reshape(-1, 2).copy()
