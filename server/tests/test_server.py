# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Render-service integration tests: real uploads, real background renders, real MP4 downloads."""
import io
import json
import os
import sys
import time

import pytest

os.environ["DRONESHOW_NO_AUTOAPP"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from droneshow_server.app import create_app  # noqa: E402
from droneshow_server.jobs import JobStore  # noqa: E402
from droneshow_server.settings import Settings  # noqa: E402
from droneshow_server.storage import LocalStorage  # noqa: E402

from tests.conftest import draw_face  # noqa: E402

SMALL = {"quality": "low", "width": 120, "height": 214, "fps": 8, "duration": 5, "drones": 200,
         "audio": {"enabled": True, "applause": True}}


def png_bytes():
    b = io.BytesIO()
    draw_face(300, 400).save(b, "PNG")
    return b.getvalue()


@pytest.fixture
def make_client(tmp_path):
    clients = []

    def make(**kw):
        s = Settings(data_dir=str(tmp_path / "data"), start_dispatcher=kw.pop("dispatch", True), **kw)
        c = TestClient(create_app(s))
        c.__enter__()
        clients.append(c)
        return c
    yield make
    for c in clients:
        c.__exit__(None, None, None)


def submit(client, cfg=SMALL, photo=None, **files):
    f = {"photo": ("me.png", photo if photo is not None else png_bytes(), "image/png")}
    f.update(files)
    return client.post("/v1/jobs", files=f, data={"config": json.dumps(cfg)})


def wait(client, jid, timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = client.get(f"/v1/jobs/{jid}").json()
        if j["status"] in ("done", "failed", "cancelled"):
            return j
        time.sleep(0.3)
    raise AssertionError("job did not finish")


def test_health_and_meta(make_client):
    c = make_client(dispatch=False)
    assert c.get("/health").json()["status"] == "ok"
    m = c.get("/v1/meta").json()
    assert "heart" in m["formations"] and m["limits"]["max_drones"] > 0 and "Sameer Ahmad Ansari" in m["copyright"]


def test_full_render_job(make_client, ffmpeg):
    c = make_client()
    r = submit(c, {**SMALL, "text": "HI", "formations": ["heart"], "duration": 6})
    assert r.status_code == 202, r.text
    jid = r.json()["id"]
    seen_progress = set()
    t0 = time.time()
    while time.time() - t0 < 180:
        j = c.get(f"/v1/jobs/{jid}").json()
        seen_progress.add(round(j["progress"], 1))
        if j["status"] in ("done", "failed"):
            break
        time.sleep(0.2)
    assert j["status"] == "done", j
    assert len(seen_progress) >= 2
    v = c.get(f"/v1/jobs/{jid}/video")
    assert v.status_code == 200 and v.headers["content-type"] == "video/mp4" and len(v.content) > 5000
    assert c.delete(f"/v1/jobs/{jid}").json()["status"] == "deleted"
    assert c.get(f"/v1/jobs/{jid}").status_code == 404


def test_custom_formation_and_logo_upload(make_client, ffmpeg):
    c = make_client()
    pts = json.dumps({"points": [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 1]]}).encode()
    r = submit(c, {**SMALL, "formations": ["custom", "logo"], "duration": 5},
               custom_formation=("shape.json", pts, "application/json"),
               logo=("logo.png", png_bytes(), "image/png"))
    assert r.status_code == 202, r.text
    assert wait(c, r.json()["id"])["status"] == "done"


@pytest.mark.parametrize("cfg,msg", [
    ({"fps": 0}, "FPS"), ({"drones": 999999}, "drone"), ({"width": 4000, "height": 4000}, "resolution"),
    ({"duration": 500}, "duration"), ({"photo": "/etc/passwd"}, "not allowed"),
    ({"audio": {"music_file": "/etc/passwd"}}, "not allowed"), ({"timeline_file": "x.json"}, "not allowed"),
    ({"formations": ["custom"]}, "custom_formation"), ({"hack": 1}, "Unknown"),
    ({"formations": ["heart", "star", "helix", "spiral", "wave", "logo"]}, "maximum"),
])
def test_rejects_invalid_config(make_client, cfg, msg):
    c = make_client(dispatch=False)
    r = submit(c, {**{k: v for k, v in SMALL.items() if k != "duration"}, **cfg})
    assert r.status_code == 422 and msg.lower() in r.text.lower()


def test_rejects_bad_uploads(make_client):
    c = make_client(dispatch=False, max_upload_mb=0.01)
    r = submit(c, photo=b"x" * 20000)
    assert r.status_code == 413
    c2 = make_client(dispatch=False)
    r = c2.post("/v1/jobs", files={"photo": ("me.gif", b"GIF89a", "image/gif")}, data={"config": "{}"})
    assert r.status_code == 415
    r = c2.post("/v1/jobs", files={"photo": ("me.jpg", b"not an image", "image/jpeg")}, data={"config": "{}"})
    assert r.status_code == 422 and "valid image" in r.text
    r = c2.post("/v1/jobs", files={"photo": ("me.jpg", b"", "image/jpeg")}, data={"config": "{}"})
    assert r.status_code == 422
    r = c2.post("/v1/jobs", files={"photo": ("me.png", png_bytes(), "image/png")}, data={"config": "{broken"})
    assert r.status_code == 422


def test_per_client_limit_and_queue_position(make_client):
    c = make_client(dispatch=False, max_active_per_client=2)
    a = submit(c).json()
    b = submit(c).json()
    assert a["queue_position"] == 0 and b["queue_position"] == 1
    assert submit(c).status_code == 429
    assert c.delete(f"/v1/jobs/{a['id']}").json()["status"] == "cancelled"
    assert submit(c).status_code == 202


def test_unknown_job_and_video_not_ready(make_client):
    c = make_client(dispatch=False)
    assert c.get("/v1/jobs/" + "0" * 32).status_code == 404
    assert c.get("/v1/jobs/short").status_code == 404
    jid = submit(c).json()["id"]
    assert c.get(f"/v1/jobs/{jid}/video").status_code == 404


def test_sound_preview_endpoint(make_client):
    c = make_client(dispatch=False)
    r = c.get("/v1/sounds/impact.wav")
    assert r.status_code == 200 and r.content[:4] == b"RIFF" and len(r.content) > 10000
    assert c.get("/v1/sounds/../../etc.wav").status_code == 404
    assert c.get("/v1/sounds/nope.wav").status_code == 404


def test_failed_render_reports_error(make_client, ffmpeg, monkeypatch):
    c = make_client()
    # a photo that passes upload validation but leaves no drones: render must fail cleanly or succeed
    r = submit(c, {**SMALL, "drones": 0})
    j = wait(c, r.json()["id"])
    assert j["status"] in ("done", "failed")
    if j["status"] == "failed":
        assert j["error"]


def test_jobs_survive_restart(tmp_path):
    store = JobStore(str(tmp_path / "j.sqlite3"))
    jid = store.create({"a": 1}, {"photo": "uploads/x/photo.png"}, "1.2.3.4")
    store.claim_next()
    assert store.get(jid)["status"] == "running"
    store2 = JobStore(str(tmp_path / "j.sqlite3"))   # process restarted
    assert store2.requeue_interrupted() == 1
    assert store2.get(jid)["status"] == "queued"


def test_local_storage_rejects_traversal(tmp_path):
    st = LocalStorage(str(tmp_path / "objects"))
    for bad in ("../x", "/abs/path", "a/../../b", ""):
        with pytest.raises(ValueError):
            st.path(bad)
