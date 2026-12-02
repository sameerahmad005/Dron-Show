# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
import json

import numpy as np
import pytest
from PIL import Image

from droneshow.choreography import Choreographer, match
from droneshow.errors import ConfigError
from droneshow.fireworks import STYLES, Fireworks
from droneshow.formations import REGISTRY, FormationContext, make_formation
from droneshow.portrait import PortraitOptions, build_portrait
from droneshow.timeline import CameraKey, Segment, Timeline, Window, default_timeline

from .conftest import draw_face


@pytest.fixture(scope="module")
def portrait():
    return build_portrait(draw_face(), 800, PortraitOptions())


def ctx_for(n, portrait=None, **kw):
    return FormationContext(n=n, rng=np.random.default_rng(1), portrait=portrait, **kw)


# ------------------------------------------------------------------ formations
@pytest.mark.parametrize("name", [k for k in REGISTRY if k not in ("custom",)])
@pytest.mark.parametrize("n", [0, 1, 7, 500])
def test_every_formation_positions(name, n, portrait):
    f = make_formation(name, ctx_for(n, portrait, caption="HI"))
    for t in (0.0, 1.3, 17.0):
        p = f.positions(t)
        assert p.shape == (n, 3) and np.isfinite(p).all()
        assert f.colors(t).shape == (n, 3)
        assert f.brightness(t).shape == (n,)
    if n:
        assert np.abs(f.positions(2.0)).max() < 3.0


def test_unknown_formation():
    with pytest.raises(ConfigError):
        make_formation("pyramid", ctx_for(10))


def test_portrait_formation_needs_photo():
    with pytest.raises(ConfigError):
        make_formation("portrait", ctx_for(10))


def test_hidden_drones_when_shape_is_small(portrait):
    f = make_formation("portrait", ctx_for(len(portrait) + 100, portrait))
    assert (f.bri == 0).sum() == 100


def test_permute_keeps_arrays_aligned():
    f = make_formation("vortex", ctx_for(50))
    before = f.r.copy()
    idx = np.arange(50)[::-1]
    f.permute(idx)
    assert np.array_equal(f.r, before[idx])


def test_custom_formation_json_csv_image(tmp_path):
    j = tmp_path / "c.json"
    j.write_text(json.dumps({"points": [[0, 0, 0], [1, 1, 0], [2, 0, 1]], "colors": [[255, 0, 0]] * 3, "spin": 0}))
    f = make_formation("custom", ctx_for(10, custom_path=str(j)))
    assert (f.bri > 0).sum() == 3 and f.col[f.bri > 0][0, 0] == pytest.approx(1.0)
    c = tmp_path / "c.csv"
    c.write_text("x,y,z\n0,0,0\n1,0,0\n0,1,0\n1,1,1\n")
    f = make_formation("custom", ctx_for(4, custom_path=str(c)))
    assert (f.bri > 0).sum() == 4
    im = tmp_path / "shape.png"
    img = Image.new("L", (100, 100), 0)
    img.paste(255, (20, 20, 80, 80))
    img.save(im)
    f = make_formation("custom", ctx_for(200, custom_path=str(im)))
    assert (f.bri > 0).sum() > 150


@pytest.mark.parametrize("content", ['{"points": []}', '{"pts": 1}', "not json", '{"points": [["a","b","c"]]}'])
def test_custom_formation_invalid(tmp_path, content):
    p = tmp_path / "bad.json"
    p.write_text(content)
    with pytest.raises(ConfigError):
        make_formation("custom", ctx_for(10, custom_path=str(p)))


def test_custom_formation_missing_file():
    with pytest.raises(ConfigError, match="not found"):
        make_formation("custom", ctx_for(10, custom_path="nope.json"))


# ------------------------------------------------------------------ assignment
def test_match_is_permutation_and_beats_random():
    rng = np.random.default_rng(3)
    A = rng.normal(size=(2000, 3)).astype(np.float32)
    B = (rng.random((2000, 3)) * 2 - 1).astype(np.float32)
    p = match(A, B)
    assert sorted(p.tolist()) == list(range(2000))
    cost = np.linalg.norm(A - B[p], axis=1).mean()
    rand = np.linalg.norm(A - B[rng.permutation(2000)], axis=1).mean()
    assert cost < rand * 0.6


def test_match_edge_cases():
    assert len(match(np.zeros((0, 3)), np.zeros((0, 3)))) == 0
    assert match(np.zeros((1, 3)), np.ones((1, 3))).tolist() == [0]
    with pytest.raises(ValueError):
        match(np.zeros((2, 3)), np.zeros((3, 3)))


# ------------------------------------------------------------------ timeline
@pytest.mark.parametrize("t,name", [(1.0, "intro"), (5.0, "launch"), (9.0, "vortex"), (13.0, "sphere_forming"),
                                    (17.0, "sphere"), (21.0, "portrait_forming"), (27.0, "reveal"),
                                    (31.0, "finale"), (32.9, "finale")])
def test_default_timeline_matches_spec(t, name):
    tl = default_timeline(caption=True)
    assert tl.duration == 33.0
    assert tl.phase_at(t).name == name


def test_extra_formations_extend_timeline():
    tl = default_timeline(["heart", "helix"])
    assert tl.duration == 43.0
    assert [s.formation for s in tl.segments][3:5] == ["heart", "helix"]
    assert tl.phase_at(20.0).name == "heart_forming"


def test_timeline_scaling_and_roundtrip(tmp_path):
    tl = default_timeline(["star"], duration=20.0)
    assert tl.duration == 20.0
    assert tl.segments[-1].start < 20.0
    p = tmp_path / "tl.json"
    tl.save(str(p))
    tl2 = Timeline.load(str(p))
    assert tl2.to_dict() == tl.to_dict()


@pytest.mark.parametrize("bad", [
    {"segments": [], "duration": 10},
    {"segments": [{"formation": "sphere", "start": 1}], "duration": 10},
    {"segments": [{"formation": "ground", "start": 0}, {"formation": "sphere", "start": 5, "transition": 9}], "duration": 10},
    {"segments": [{"formation": "ground", "start": 0}, {"formation": "sphere", "start": 2, "style": "teleport"}], "duration": 10},
    {"segments": [{"formation": "ground", "start": 0}], "duration": -1},
    {"duration": 10},
])
def test_invalid_timelines(bad):
    with pytest.raises(ConfigError):
        Timeline.from_dict(bad)


def test_timeline_load_errors(tmp_path):
    with pytest.raises(ConfigError):
        Timeline.load(str(tmp_path / "missing.json"))
    p = tmp_path / "broken.json"
    p.write_text("{")
    with pytest.raises(ConfigError):
        Timeline.load(str(p))


def test_windows_and_beat():
    tl = default_timeline()
    fw = tl.fireworks[0]
    assert tl.window_amount(tl.fireworks, (fw.start + fw.end) / 2) == 1.0
    assert tl.window_amount(tl.fireworks, 0.5) == 0.0
    assert 0.0 <= tl.beat(3.3) <= 1.0 and tl.beat(0.0) == 1.0


# ------------------------------------------------------------------ choreography
def _chor(n=300, portrait=None):
    tl = default_timeline(["spiral"])
    ctx = ctx_for(n, portrait)
    forms = []
    for k, s in enumerate(tl.segments):
        if k and s.formation == tl.segments[k - 1].formation:
            forms.append(forms[-1])
        else:
            forms.append(make_formation(s.formation, ctx))
    return tl, forms, Choreographer(forms, tl, np.random.default_rng(2))


def test_transitions_are_continuous(portrait):
    tl, forms, ch = _chor(len(portrait), portrait)
    for k, s in enumerate(tl.segments[1:], start=1):
        if s.transition == 0 or forms[k] is forms[k - 1]:
            continue
        t0 = s.start + 1e-4
        st = ch.state(t0)
        assert np.allclose(st.pos, forms[k - 1].positions(t0), atol=2e-3), s.formation
        t1 = s.start + s.transition - 1e-4
        st = ch.state(t1)
        assert np.allclose(st.pos, forms[k].positions(t1), atol=2e-2), s.formation
        # no teleporting: max per-frame displacement stays bounded at 30 fps
        prev = ch.state(s.start).pos.copy()
        for i in range(1, int(s.transition * 30)):
            cur = ch.state(s.start + i / 30).pos
            assert np.abs(cur - prev).max() < 0.25
            prev = cur.copy()


def test_every_phase_produces_state(portrait):
    tl, _, ch = _chor(len(portrait), portrait)
    names = set()
    for t in np.arange(0, tl.duration, 0.25):
        st = ch.state(float(t))
        assert np.isfinite(st.pos).all() and np.isfinite(st.bri).all() and (st.bri >= 0).all()
        names.add(st.phase)
    assert {"intro", "launch", "vortex", "sphere_forming", "sphere", "spiral_forming", "spiral",
            "portrait_forming", "reveal", "finale"} <= names


# ------------------------------------------------------------------ fireworks
def test_firework_lifecycle_and_determinism():
    w = [Window(2.0, 8.0)]
    a = Fireworks(w, np.random.default_rng(5))
    b = Fireworks(w, np.random.default_rng(5))
    assert len(a.shells) > 3
    assert a.active_count(1.0) == 0
    mid = (a.shells[0].burst_t + 0.3)
    assert a.active_count(mid) > 0
    assert a.active_count(60.0) == 0                 # every particle dies
    pa, ca, ia = a.points(mid)
    pb, _, _ = b.points(mid)
    assert np.array_equal(pa, pb)                    # stateless + seeded => identical frames
    assert np.isfinite(pa).all() and (ia >= 0).all()
    ev = a.events()
    assert sum(e.kind == "burst" for e in ev) == len(a.shells)
    assert all(e.t >= 0 for e in ev)


def test_fireworks_all_styles_and_gravity():
    fw = Fireworks([Window(0.0, 30.0)], np.random.default_rng(9), density=0.5)
    assert set(s.style for s in fw.shells) <= set(STYLES)
    s0 = fw.shells[0]
    p_early = fw.kin(fw.p0[:1], fw.v0[:1] * 0, fw.k[:1], np.array([0.1], np.float32))
    p_late = fw.kin(fw.p0[:1], fw.v0[:1] * 0, fw.k[:1], np.array([1.5], np.float32))
    assert p_late[0, 1] < p_early[0, 1] < s0.burst[1] + 1e-6  # falls under gravity


def test_fireworks_disabled():
    fw = Fireworks([Window(0, 10)], np.random.default_rng(1), enabled=False)
    assert not fw.shells and len(fw.points(5.0)[0]) == 0 and fw.flash_level(5.0) == 0.0


def test_camera_keys_interpolate():
    from droneshow.camera import Camera
    cam = Camera([CameraKey(0, yaw=0.0, dist=2.0), CameraKey(10, yaw=1.0, dist=3.0)], handheld=0)
    assert cam.pose(-1).yaw == 0.0 and cam.pose(5).yaw == pytest.approx(0.5)
    assert cam.pose(20).dist == 3.0


def test_segment_names():
    s = Segment("heart", 3.0, 2.0)
    assert s.hold_name == "heart" and s.transition_name == "heart_forming"
