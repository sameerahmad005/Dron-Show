# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""MP4 export, CLI and integrity tests (these run the real FFmpeg binary)."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from droneshow import integrity
from droneshow.cli import build_parser, config_from_args, main
from droneshow.errors import ExportError, IntegrityError
from droneshow.export import export_video, probe
from droneshow.show import Show

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------ export
def test_mp4_export_with_audio(tmp_path, face_path, ffmpeg):
    out = str(tmp_path / "show.mp4")
    rc = main(["--photo", face_path, "--export", out, "--quality", "low", "--size", "180x320", "--fps", "12",
               "--duration", "6", "--drones", "400", "--text", "HI"])
    assert rc == 0 and os.path.getsize(out) > 10_000
    info = probe(out)
    assert info["video"] == {"codec": "h264", "width": 180, "height": 320}
    assert info["audio"]["codec"] == "aac" and info["audio"]["rate"] == 44100
    assert info["video_seconds"] == pytest.approx(6.0, abs=1 / 12 + 1e-3)
    assert abs(info["audio_seconds"] - info["video_seconds"]) < 0.05       # audio matches video
    md = info["metadata"]
    assert md["artist"] == "Sameer Ahmad" and "Sameer Ahmad Ansari" in md["copyright"]
    assert not [f for f in os.listdir(tmp_path) if f.endswith(".tmp.mp4")]  # temp files cleaned


def test_mp4_export_without_sound(tmp_path, small_cfg, ffmpeg):
    out = str(tmp_path / "silent.mp4")
    show = Show(small_cfg(duration=5.0), 180, 320)
    res = export_video(show, out, 10)
    assert res["frames"] == 50
    info = probe(out)
    assert info["audio"] is None and info["video_seconds"] == pytest.approx(5.0, abs=0.11)


def test_ffmpeg_missing(tmp_path, small_cfg, monkeypatch):
    monkeypatch.setattr("droneshow.export.find_ffmpeg", lambda: None)
    show = Show(small_cfg(duration=5.0), 180, 320)
    with pytest.raises(ExportError, match="FFmpeg"):
        export_video(show, str(tmp_path / "x.mp4"), 10)


def test_ffmpeg_missing_cli_exit_code(tmp_path, face_path, monkeypatch, capsys):
    monkeypatch.setattr("droneshow.export.find_ffmpeg", lambda: None)
    rc = main(["--photo", face_path, "--export", str(tmp_path / "x.mp4"), "--no-sound", "--quality", "low",
               "--size", "180x320", "--duration", "5"])
    assert rc == ExportError.exit_code and "FFmpeg" in capsys.readouterr().err


def test_export_bad_output(tmp_path, small_cfg, ffmpeg):
    show = Show(small_cfg(duration=5.0), 180, 320)
    with pytest.raises(ExportError, match=".mp4"):
        export_video(show, str(tmp_path / "x.avi"), 10)
    with pytest.raises(ExportError, match="does not exist"):
        export_video(show, str(tmp_path / "nope" / "x.mp4"), 10)


def test_ffmpeg_failure_is_reported(tmp_path, small_cfg):
    show = Show(small_cfg(duration=5.0), 180, 320)
    fake = tmp_path / ("fakeffmpeg.bat" if os.name == "nt" else "fakeffmpeg.sh")
    if os.name == "nt":
        fake.write_text("@echo off\r\nexit /b 1\r\n")
    else:
        fake.write_text("#!/bin/sh\nexit 1\n")
        fake.chmod(0o755)
    with pytest.raises(ExportError):
        export_video(show, str(tmp_path / "x.mp4"), 10, ffmpeg=str(fake))


# ------------------------------------------------------------------ CLI
def test_cli_progress_json(tmp_path, face_path, ffmpeg, capsys):
    out = str(tmp_path / "p.mp4")
    rc = main(["--photo", face_path, "--export", out, "--quality", "low", "--size", "120x214", "--fps", "8",
               "--duration", "5", "--drones", "200", "--no-sound", "--progress-json"])
    assert rc == 0
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    prog = [x["progress"] for x in lines if x["event"] == "progress"]
    assert prog == sorted(prog) and prog[-1] == 1.0
    assert lines[-1]["event"] == "done" and lines[-1]["frames"] == 40


@pytest.mark.parametrize("args,code", [
    (["--fps", "0"], 2), (["--size", "abc"], 2), (["--duration", "-4"], 2), (["--drones", "-5"], 2),
    (["--formations", "pyramid"], 2), (["--photo", "missing.jpg", "--export", "x.mp4"], 2),
    (["--sfx", "nonsense"], 2), (["--theme", "#zzzzzz"], 2),
])
def test_cli_invalid_arguments(args, code, capsys):
    assert main(args + ["--no-sound"]) == code
    assert "Error:" in capsys.readouterr().err


def test_cli_argparse_errors():
    with pytest.raises(SystemExit) as e:
        main(["--quality", "insane"])
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        main(["--fps", "fast"])
    assert e.value.code == 2


def test_cli_about_version_integrity(capsys):
    assert main(["--about"]) == 0
    out = capsys.readouterr().out
    assert "Sameer Ahmad Ansari" in out and "github.com/sameerahmad005" in out
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0
    assert main(["--verify-integrity"]) == 0
    assert "verified" in capsys.readouterr().out


def test_cli_dump_timeline_and_reuse(tmp_path, face_path, capsys):
    p = str(tmp_path / "tl.json")
    assert main(["--formations", "heart,star", "--dump-timeline", p]) == 0
    data = json.load(open(p))
    assert [s["formation"] for s in data["segments"]][3:5] == ["heart", "star"]
    a = build_parser().parse_args(["--timeline", p, "--photo", face_path])
    assert config_from_args(a).timeline_file == p


def test_cli_list_and_preview_sounds(tmp_path, capsys):
    assert main(["--list-sounds"]) == 0
    assert "firework_burst" in capsys.readouterr().out
    out = str(tmp_path / "boom.wav")
    assert main(["--preview-sound", "impact", "--preview-out", out]) == 0
    assert os.path.getsize(out) > 44100
    assert main(["--preview-sound", "nope", "--preview-out", out]) == 5


def test_cli_export_audio_only(tmp_path):
    out = str(tmp_path / "track.wav")
    assert main(["--export-audio", out, "--duration", "6", "--applause"]) == 0
    import wave
    with wave.open(out) as w:
        assert w.getnframes() == 6 * 44100 and w.getnchannels() == 2


def test_cli_backwards_compatible_flags(face_path):
    a = build_parser().parse_args(["--photo", face_path, "--drones", "3000", "--color", "photo", "--bg", "keep",
                                   "--dark-cut", "20", "--invert", "--no-music", "--loop", "--loop-after", "30",
                                   "--seed", "3", "--text", "AARZOO", "--size", "1280x720"])
    cfg = config_from_args(a)
    assert (cfg.drones, cfg.color, cfg.bg, cfg.dark_cut, cfg.invert, cfg.width, cfg.height) == \
           (3000, "photo", "keep", 20, True, 1280, 720)
    assert cfg.audio.music_volume == 0.0 and a.loop and a.loop_after == 30


def test_legacy_entry_point_runs():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "drone_show.py"), "--about"], capture_output=True,
                       text=True, cwd=ROOT)
    assert r.returncode == 0 and "Drone Show" in r.stdout


def test_module_entry_point_runs():
    r = subprocess.run([sys.executable, "-m", "droneshow", "--version"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0 and "2.0.0" in r.stdout


# ------------------------------------------------------------------ integrity
@pytest.fixture
def asset_copy(tmp_path):
    d = tmp_path / "assets"
    shutil.copytree(integrity.ASSET_DIR, d)
    return d


def test_integrity_ok():
    assert set(integrity.verify()) == set(integrity.ESSENTIAL)


def test_integrity_missing_asset(asset_copy):
    os.remove(asset_copy / "logo.png")
    with pytest.raises(IntegrityError) as e:
        integrity.verify(str(asset_copy))
    assert e.value.missing == ["logo.png"] and "missing: logo.png" in str(e.value)


def test_integrity_corrupted_asset(asset_copy):
    with open(asset_copy / "NOTICE.txt", "ab") as f:
        f.write(b"tampered")
    with pytest.raises(IntegrityError) as e:
        integrity.verify(str(asset_copy))
    assert e.value.corrupted == ["NOTICE.txt"]


def test_integrity_missing_or_broken_manifest(asset_copy):
    (asset_copy / "MANIFEST.json").write_text("{nope")
    with pytest.raises(IntegrityError, match="unreadable"):
        integrity.verify(str(asset_copy))
    os.remove(asset_copy / "MANIFEST.json")
    with pytest.raises(IntegrityError, match="missing"):
        integrity.verify(str(asset_copy))


def test_cli_fails_clearly_on_integrity_error(monkeypatch, capsys):
    def bad():
        raise IntegrityError("Essential application assets failed the integrity check (missing: logo.png).")
    monkeypatch.setattr(integrity, "verify", bad)
    assert main(["--list-sounds"]) == IntegrityError.exit_code
    assert "integrity" in capsys.readouterr().err


def test_cli_default_shapes_and_none():
    p = build_parser()
    assert config_from_args(p.parse_args([])).formations == ["double_sphere", "heart"]
    assert config_from_args(p.parse_args(["--text", "SAM"])).formations == ["double_sphere", "heart", "text"]
    assert config_from_args(p.parse_args(["--formations", "none"])).formations == []
    assert config_from_args(p.parse_args(["--formations", "spiral,star"])).formations == ["spiral", "star"]
