# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Command line interface.

    python -m droneshow                         # live window, newest photo in this folder
    python -m droneshow --photo me.jpg --export show.mp4
    python -m droneshow --formations heart,helix --text "HAPPY BIRTHDAY" --quality ultra --export s.mp4
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional

from .about import APP_NAME, VERSION, about_text
from .config import (BG_MODES, COLOR_PROFILES, EXTRA_FORMATIONS, QUALITY_PRESETS, SOUND_CUES, AudioConfig,
                     ShowConfig, parse_size)
from .errors import ConfigError, DroneShowError

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# shapes flown by default from the command line (between the sphere and the portrait)
DEFAULT_SHAPES = ("double_sphere", "heart")

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="droneshow", description=f"{APP_NAME} v{VERSION} - photo to drone light show",
                                 epilog="Live keys: SPACE pause | R restart | F fullscreen | S screenshot | "
                                        "M mute | +/- volume | ESC quit")
    g = ap.add_argument_group("input")
    g.add_argument("--photo", help="photo (jpg/jpeg/png/webp/bmp). Default: newest photo in this folder")
    g.add_argument("--text", help='caption made of drones in the final shot, e.g. --text "AARZOO"')
    g.add_argument("--logo", help="image used by the 'logo' formation (default: built-in emblem)")
    g.add_argument("--custom-formation", help="custom formation: .json, .csv (x,y,z[,r,g,b]) or an image")
    g = ap.add_argument_group("show")
    g.add_argument("--quality", choices=list(QUALITY_PRESETS), default="high")
    g.add_argument("--drones", type=int, help="number of drones (default from quality preset)")
    g.add_argument("--formations", default="auto",
                   help=f"extra formations, comma separated: {','.join(EXTRA_FORMATIONS)}. "
                        f"Default 'auto' = {','.join(DEFAULT_SHAPES)} (+ text when --text is given); "
                        "'none' = classic vortex -> sphere -> portrait")
    g.add_argument("--timeline", help="JSON timeline file (see --dump-timeline)")
    g.add_argument("--config", help="JSON show config (ShowConfig fields); used by the render service")
    g.add_argument("--duration", type=float, help="show length in seconds (timeline is scaled)")
    g.add_argument("--fps", type=int, default=30)
    g.add_argument("--size", help="WxH, e.g. 1080x1920 (tall) or 1920x1080 (wide)")
    g.add_argument("--theme", default="electric", help="formation colour: electric, violet, gold, cyan, rose, white, "
                                                       "emerald or #rrggbb")
    g.add_argument("--no-fireworks", action="store_true")
    g.add_argument("--seed", type=int, default=7)
    g = ap.add_argument_group("portrait")
    g.add_argument("--color", choices=COLOR_PROFILES, default="warm", help="portrait colour profile")
    g.add_argument("--bg", choices=BG_MODES, default="auto", help="background removal: auto, ai (rembg), keep")
    g.add_argument("--dark-cut", type=float, default=16, help="%% of darkest pixels left empty (0-60)")
    g.add_argument("--invert", action="store_true", help="for photos where the subject is darker than the background")
    g.add_argument("--brightness", type=float, default=1.0, help="portrait brightness 0.2-2")
    g.add_argument("--contrast", type=float, default=1.0, help="local contrast 0-3")
    g.add_argument("--density", type=float, default=1.0, help="drone density multiplier 0.25-2 (preset counts)")
    g.add_argument("--detail", type=float, default=0.5, help="facial feature emphasis 0-1")
    g.add_argument("--rotate", type=int, default=0, choices=(0, 90, 180, 270))
    g = ap.add_argument_group("sound")
    g.add_argument("--no-sound", action="store_true", help="disable all audio")
    g.add_argument("--mute", action="store_true", help="start muted (live) / silent track (export)")
    g.add_argument("--music", help="custom music file (wav/mp3/ogg), or 'auto' to use an audio file in this folder")
    g.add_argument("--no-music", action="store_true", help="effects only, no music")
    g.add_argument("--master-volume", type=float, default=0.9)
    g.add_argument("--music-volume", type=float, default=0.7)
    g.add_argument("--effects-volume", type=float, default=0.85)
    g.add_argument("--sfx", action="append", default=[], metavar="CUE=FILE", help="replace a sound, e.g. --sfx impact=boom.wav")
    g.add_argument("--applause", action="store_true", help="add crowd applause after the reveal")
    g.add_argument("--list-sounds", action="store_true")
    g.add_argument("--preview-sound", metavar="CUE", help="play (or save with --preview-out) one sound")
    g.add_argument("--preview-out", help="WAV path for --preview-sound")
    g = ap.add_argument_group("output")
    g.add_argument("--export", metavar="OUT.mp4", help="render a video file instead of opening a window")
    g.add_argument("--export-audio", metavar="OUT.wav", help="render only the soundtrack")
    g.add_argument("--progress-json", action="store_true", help="machine-readable progress lines (render service)")
    g.add_argument("--loop", action="store_true", help="restart automatically (live)")
    g.add_argument("--loop-after", type=float, help="with --loop: restart after this many seconds (default: show length)")
    g.add_argument("--dump-timeline", metavar="FILE.json", help="write the timeline that would be used, then exit")
    g = ap.add_argument_group("about")
    g.add_argument("--about", action="store_true")
    g.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION}")
    g.add_argument("--verify-integrity", action="store_true", help="check essential assets, then exit")
    return ap


def config_from_args(a) -> ShowConfig:
    if getattr(a, "config", None):
        try:
            with open(a.config, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            raise ConfigError(f"Cannot read config {a.config}: {e}") from e
        cfg = ShowConfig.from_dict(data)
        if a.photo:
            cfg.photo = a.photo
        return cfg.validate()
    sounds = {}
    for item in a.sfx:
        if "=" not in item:
            raise ConfigError(f"--sfx expects CUE=FILE (got {item!r})")
        k, v = item.split("=", 1)
        sounds[k.strip()] = v.strip()
    music = a.music
    if music == "auto":
        from .audio.audio_io import SUPPORTED_AUDIO
        found = sorted(f for f in os.listdir(".") if f.lower().endswith(SUPPORTED_AUDIO)
                       and not f.lower().startswith(("drone_show", "preview_")))
        music = found[0] if found else None
    audio = AudioConfig(enabled=not a.no_sound, master_volume=a.master_volume, music_volume=0.0 if a.no_music
                        else a.music_volume, effects_volume=a.effects_volume, mute=a.mute, music_file=music,
                        custom_sounds=sounds, applause=a.applause)
    w = h = None
    if a.size:
        w, h = parse_size(a.size)
    spec = (a.formations or "").strip().lower()
    if spec == "auto":
        forms = list(DEFAULT_SHAPES) + (["text"] if a.text and a.text.strip() else [])
    elif spec in ("", "none"):
        forms = []
    else:
        forms = [f.strip() for f in a.formations.split(",") if f.strip()]
    return ShowConfig(photo=a.photo, drones=a.drones, width=w, height=h, fps=a.fps, duration=a.duration,
                      quality=a.quality, text=a.text, color=a.color, theme=a.theme, bg=a.bg, dark_cut=a.dark_cut,
                      invert=a.invert, brightness=a.brightness, contrast=a.contrast, density=a.density,
                      detail=a.detail, rotate=a.rotate, formations=forms, timeline_file=a.timeline,
                      custom_formation=a.custom_formation, logo=a.logo, fireworks=not a.no_fireworks, seed=a.seed,
                      audio=audio).validate()


def main(argv: Optional[List[str]] = None) -> int:
    a = build_parser().parse_args(argv)
    progress_json = a.progress_json

    def status(msg: str):
        if progress_json:
            print(json.dumps({"event": "status", "message": msg}), flush=True)
        else:
            print(msg, flush=True)

    try:
        return _run(a, status)
    except DroneShowError as e:
        if progress_json:
            print(json.dumps({"event": "error", "message": str(e), "code": e.exit_code}), flush=True)
        else:
            print(f"Error: {e}", file=sys.stderr)
        return e.exit_code
    except KeyboardInterrupt:
        return 130


def _run(a, status) -> int:
    from . import integrity
    if a.about:
        print(about_text())
        return 0
    if a.verify_integrity:
        for k, v in integrity.verify().items():
            print(f"{v:>4}  {k}")
        print("All essential assets verified.")
        return 0
    integrity.verify()
    if a.list_sounds:
        print("\n".join(SOUND_CUES))
        return 0
    cfg = config_from_args(a)
    if a.preview_sound:
        from .audio.engine import preview_cue
        data = preview_cue(a.preview_sound, cfg.audio)
        if a.preview_out:
            from .audio.audio_io import write_wav
            write_wav(a.preview_out, data, cfg.audio.sample_rate)
            status(f"saved {a.preview_out}")
            return 0
        from .audio.live import LiveAudio
        live = LiveAudio(cfg.audio.sample_rate)
        if not live.ok:
            from .errors import AudioError
            raise AudioError("No audio output available. Use --preview-out FILE.wav to save the preview instead.")
        import time
        secs = live.preview(data, cfg.audio.sample_rate)
        time.sleep((secs or 0) + 0.2)
        return 0

    from .show import Show, build_timeline
    if a.dump_timeline:
        build_timeline(cfg).save(a.dump_timeline)
        status(f"saved {a.dump_timeline}")
        return 0

    exporting = bool(a.export)
    if exporting or a.export_audio:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"
    W, H = cfg.resolved_size(live=not exporting)
    search = [os.getcwd(), PROJECT_ROOT]
    tl = build_timeline(cfg)
    audio_engine = plan = None
    if cfg.audio.enabled:
        from .audio.engine import AudioEngine, plan_cues
        audio_engine = AudioEngine(cfg.audio, cfg.seed)

    if a.export_audio and not exporting:
        from .fireworks import Fireworks
        import numpy as np
        fw = Fireworks(tl.fireworks, np.random.default_rng(cfg.seed + 1), enabled=cfg.fireworks)
        eng = audio_engine or AudioEngine(cfg.audio, cfg.seed)
        stems = eng.cached_stems(tl, plan_cues(tl, fw.events(), cfg.audio.applause))
        from .audio.audio_io import write_wav
        write_wav(a.export_audio, eng.mix(stems), eng.sr)
        status(f"saved {a.export_audio}")
        return 0

    show = Show(cfg, W, H, tl, search, status)
    status(f"Drones: {show.n}  |  {W}x{H}  |  {show.duration:.1f}s  |  quality {cfg.quality}")
    if audio_engine is not None:
        plan = plan_cues(tl, show.fireworks.events(), cfg.audio.applause)

    if exporting:
        from .export import export_video, write_audio_tempfile
        job = None
        if audio_engine is not None:
            def job():
                n_frames = max(1, int(round(show.duration * cfg.fps)))
                stems = audio_engine.cached_stems(tl, plan, n_frames / cfg.fps)
                return write_audio_tempfile(audio_engine.mix(stems), audio_engine.sr)

        def progress(p, stage):
            if a.progress_json:
                print(json.dumps({"event": "progress", "progress": round(p, 4), "stage": stage}), flush=True)
            else:
                print(f"\r  {stage:<10} {p * 100:5.1f}%", end="", flush=True)

        res = export_video(show, a.export, cfg.fps, job, progress)
        if not a.progress_json:
            print()
        for w in (audio_engine.warnings if audio_engine else []):
            status(f"[!] {w}")
        status(f"done -> {a.export}  ({res['frames']} frames, {res['fps_rendered']:.1f} fps render)")
        if a.progress_json:
            print(json.dumps({"event": "done", "path": a.export, **{k: v for k, v in res.items() if k != 'path'}}),
                  flush=True)
        return 0

    from .live import run_live
    run_live(show, audio_engine, plan, loop=a.loop, screenshot_dir=os.getcwd(), status=status,
             loop_after=a.loop_after)
    return 0
