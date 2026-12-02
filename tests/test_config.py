# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
import math

import pytest

from droneshow.config import QUALITY_PRESETS, AudioConfig, ShowConfig, parse_color, parse_size
from droneshow.errors import ConfigError


@pytest.mark.parametrize("s,exp", [("1280x720", (1280, 720)), ("720X1280", (720, 1280)), (" 64x64 ", (64, 64))])
def test_parse_size_ok(s, exp):
    assert parse_size(s) == exp


@pytest.mark.parametrize("s", ["", "1280", "1280x", "x720", "abcxdef", "0x720", "10x10", "99999x720", "-5x10", "12.5x40"])
def test_invalid_resolution(s):
    with pytest.raises(ConfigError, match="resolution"):
        parse_size(s)


@pytest.mark.parametrize("fps", [0, -1, 121, 2.5, "30", True, None])
def test_invalid_fps(fps):
    with pytest.raises(ConfigError):
        ShowConfig(fps=fps).validate()


@pytest.mark.parametrize("d", [0, -3, 4.9, 601, float("nan"), "10"])
def test_invalid_duration(d):
    with pytest.raises(ConfigError):
        ShowConfig(duration=d).validate()


def test_valid_defaults_and_presets():
    for q in QUALITY_PRESETS:
        c = ShowConfig(quality=q).validate()
        assert c.resolved_drones() == QUALITY_PRESETS[q].drones
        w, h = c.resolved_size()
        assert w % 2 == 0 and h % 2 == 0


def test_density_scales_preset_drones():
    assert ShowConfig(quality="high", density=0.5).resolved_drones() == 3500
    assert ShowConfig(quality="high", drones=1234, density=2.0).resolved_drones() == 1234


@pytest.mark.parametrize("kw", [dict(drones=-1), dict(drones=50001), dict(quality="extreme"), dict(color="pink"),
                                dict(bg="magic"), dict(rotate=45), dict(dark_cut=80), dict(brightness=0),
                                dict(theme="notacolour"), dict(formations=["pyramid"]), dict(text="x" * 41),
                                dict(width=100), dict(formations=["custom"])])
def test_invalid_fields(kw):
    with pytest.raises(ConfigError):
        ShowConfig(**kw).validate()


def test_zero_drones_allowed():
    assert ShowConfig(drones=0).validate().resolved_drones() == 0


def test_audio_validation():
    with pytest.raises(ConfigError):
        AudioConfig(master_volume=1.5).validate()
    with pytest.raises(ConfigError):
        AudioConfig(custom_sounds={"bogus": "x.wav"}).validate()
    AudioConfig(custom_sounds={"impact": "x.wav"}).validate()


def test_parse_color():
    assert parse_color("#ff0000") == (1.0, 0.0, 0.0)
    assert parse_color("gold") == parse_color("GOLD")
    with pytest.raises(ConfigError):
        parse_color("#12345")


def test_from_dict_roundtrip_and_unknown_fields():
    c = ShowConfig(drones=100, text="HI", formations=["heart"]).validate()
    c2 = ShowConfig.from_dict(c.to_dict())
    assert c2.drones == 100 and c2.formations == ["heart"] and c2.audio.music_volume == c.audio.music_volume
    with pytest.raises(ConfigError, match="Unknown config"):
        ShowConfig.from_dict({"drones": 10, "evil": 1})
    with pytest.raises(ConfigError):
        ShowConfig.from_dict({"audio": {"volume_hack": 3}})
    with pytest.raises(ConfigError):
        ShowConfig.from_dict([1, 2])


def test_text_is_stripped():
    assert ShowConfig(text="  ").validate().text is None
    assert math.isfinite(ShowConfig().validate().dark_cut)
