# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""MP4 export: frames are piped to FFmpeg (zero-copy RGBX buffers) from a writer thread while
the next frame renders; the soundtrack is rendered concurrently and muxed as AAC. Video and
audio lengths are both derived from the same frame count, so they always match."""
from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Callable, Optional

from .about import video_metadata
from .errors import ExportError


def find_ffmpeg() -> Optional[str]:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def ffmpeg_cmd(ff: str, w: int, h: int, fps: int, out: str, preset: str, crf: int, audio: Optional[str],
               duration: float, title: str) -> list:
    cmd = [ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb0", "-s", f"{w}x{h}",
           "-r", str(fps), "-i", "-"]
    if audio:
        cmd += ["-i", audio, "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-t", f"{duration:.6f}", "-movflags", "+faststart+use_metadata_tags"]
    for k, v in video_metadata(title).items():
        cmd += ["-metadata", f"{k}={v}"]
    return cmd + [out]


def export_video(show, out_path: str, fps: int, audio_job: Optional[Callable[[], Optional[str]]] = None,
                 progress: Callable[[float, str], None] = lambda p, s: None, start: float = 0.0,
                 ffmpeg: Optional[str] = None) -> dict:
    """Render ``show`` to ``out_path``. ``audio_job`` returns a *temporary* WAV path (or None); it runs
    in a background thread while video frames are produced and the file is deleted after muxing."""
    ff = ffmpeg or find_ffmpeg()
    if not ff:
        raise ExportError("Video export needs FFmpeg. Install it (https://ffmpeg.org) or run: "
                          "pip install imageio-ffmpeg")
    if not out_path.lower().endswith((".mp4", ".m4v", ".mov")):
        raise ExportError("Output file must end with .mp4")
    out_dir = os.path.dirname(os.path.abspath(out_path))
    if not os.path.isdir(out_dir):
        raise ExportError(f"Output folder does not exist: {out_dir}")
    W, H = show.W, show.H
    duration = show.duration - start
    n_frames = max(1, int(round(duration * fps)))
    duration = n_frames / fps
    q = show.cfg.preset
    show.renderer.set_decay(q.trail_decay, fps)

    audio_result = {}
    th_audio = None
    if audio_job is not None:
        def run_audio():
            try:
                audio_result["path"] = audio_job()
            except Exception as e:  # reported after video render
                audio_result["error"] = e
        th_audio = threading.Thread(target=run_audio, daemon=True)
        th_audio.start()

    tmp_video = out_path + ".video.tmp.mp4"
    cmd = ffmpeg_cmd(ff, W, H, fps, tmp_video if audio_job else out_path, q.x264_preset, q.crf, None,
                     duration, "Drone Show")
    try:
        errlog = tempfile.TemporaryFile()  # file, not a pipe: a chatty FFmpeg can never fill it and stall
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errlog)
    except OSError as e:
        raise ExportError(f"Cannot start FFmpeg ({ff}): {e}") from e

    frames: "queue.Queue" = queue.Queue(maxsize=1)
    err = {}

    def writer():
        # Never stop consuming the queue: if FFmpeg dies we record the error and keep draining,
        # so the render loop can never block on a full queue (deadlock).
        while True:
            f = frames.get()
            if f is None:
                break
            if err:
                continue
            try:
                proc.stdin.write(memoryview(f).cast("B"))
            except (BrokenPipeError, OSError, ValueError) as e:
                err["w"] = e

    th = threading.Thread(target=writer, daemon=True)
    th.start()
    t0 = time.time()
    show.reset()
    try:
        # warm-up so trails/motion blur are already established on the first exported frame
        if start > 0:
            for k in range(min(8, int(start * fps)), 0, -1):
                show.frame(start - k / fps)
        for i in range(n_frames):
            if err:
                break
            frames.put(show.frame(start + i / fps))  # ring of 3 buffers: 1 being written, 1 queued, 1 rendering
            if i % 10 == 0 or i == n_frames - 1:
                progress((i + 1) / n_frames * (0.92 if audio_job else 1.0), "rendering")
    finally:
        frames.put(None)
        th.join()
        try:
            proc.stdin.close()
        except OSError:
            pass
        proc.wait()
    errlog.seek(0)
    stderr = errlog.read().decode(errors="replace")
    errlog.close()
    if err or proc.returncode != 0:
        _rm(tmp_video)
        raise ExportError(f"FFmpeg failed (code {proc.returncode}): {stderr.strip()[:500] or err.get('w')}")
    render_s = time.time() - t0

    if audio_job is not None:
        progress(0.93, "audio")
        th_audio.join()
        if "error" in audio_result:
            _rm(tmp_video)
            raise ExportError(f"Audio rendering failed: {audio_result['error']}")
        wav = audio_result.get("path")
        if wav:
            progress(0.96, "muxing")
            mux = [ff, "-y", "-loglevel", "error", "-i", tmp_video, "-i", wav, "-map", "0:v:0", "-map", "1:a:0",
                   "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{duration:.6f}",
                   "-movflags", "+faststart+use_metadata_tags"]
            for k, v in video_metadata().items():
                mux += ["-metadata", f"{k}={v}"]
            r = subprocess.run(mux + [out_path], capture_output=True)
            _rm(tmp_video)
            _rm(wav)  # audio_job hands over a temporary WAV
            if r.returncode != 0:
                raise ExportError(f"FFmpeg mux failed: {r.stderr.decode(errors='replace')[:500]}")
        else:
            os.replace(tmp_video, out_path)
    progress(1.0, "done")
    return {"path": out_path, "frames": n_frames, "duration": duration, "render_seconds": render_s,
            "fps_rendered": n_frames / max(render_s, 1e-6)}


def _rm(p):
    try:
        os.remove(p)
    except OSError:
        pass


def probe(path: str, ffmpeg: Optional[str] = None) -> dict:
    """Minimal media probe using ``ffmpeg -i`` (ffprobe is not always available).

    Reports container duration, stream codecs, metadata tags and the *decoded* length of the
    video and audio streams separately (``video_seconds`` / ``audio_seconds``)."""
    ff = ffmpeg or find_ffmpeg()
    if not ff:
        raise ExportError("FFmpeg not found")
    r = subprocess.run([ff, "-hide_banner", "-i", path], capture_output=True)
    txt = r.stderr.decode(errors="replace")
    head = txt.split("Output #0")[0]
    info = {"raw": txt, "video": None, "audio": None, "metadata": {}}
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", head)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    m = re.search(r"Video: (\w+).*?, (\d+)x(\d+)", head)
    if m:
        info["video"] = {"codec": m.group(1), "width": int(m.group(2)), "height": int(m.group(3))}
    m = re.search(r"Audio: (\w+).*?, (\d+) Hz", head)
    if m:
        info["audio"] = {"codec": m.group(1), "rate": int(m.group(2))}
    for k in ("title", "artist", "copyright", "comment"):
        mm = re.search(rf"^\s+{k}\s*:\s*(.+)$", head, re.M)
        if mm:
            info["metadata"][k] = mm.group(1).strip()
    for kind, sel in (("video", "0:v:0"), ("audio", "0:a:0")):
        if info[kind] is None:
            continue
        rr = subprocess.run([ff, "-hide_banner", "-i", path, "-map", sel, "-f", "null", "-"], capture_output=True)
        tt = re.findall(r"time=(\d+):(\d+):(\d+\.\d+)", rr.stderr.decode(errors="replace"))
        if tt:
            h, mi, s = tt[-1]
            info[f"{kind}_seconds"] = int(h) * 3600 + int(mi) * 60 + float(s)
    return info


def write_audio_tempfile(mix, sr) -> str:
    from .audio.audio_io import write_wav
    fd, path = tempfile.mkstemp(suffix=".wav", prefix="droneshow_")
    os.close(fd)
    write_wav(path, mix, sr)
    return path
