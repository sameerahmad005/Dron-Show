# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Drone Show render service (FastAPI).

Runs on any always-on container host (Render, Railway, Fly.io, a VPS, ...). The Vercel
frontend talks to it directly from the browser, so large photo uploads and long renders never
pass through Vercel's serverless functions (4.5 MB body / max-duration limits).

    uvicorn droneshow_server.app:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import json
import os
import tempfile
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response

from droneshow import integrity
from droneshow.about import APP_NAME, COPYRIGHT, DEVELOPER, GITHUB, VERSION, WEBSITE
from droneshow.config import (BG_MODES, COLOR_PROFILES, EXTRA_FORMATIONS, QUALITY_PRESETS, SOUND_CUES, THEMES,
                              AudioConfig, ShowConfig)
from droneshow.errors import DroneShowError
from droneshow.photo import load_image

from .jobs import Dispatcher, JobStore
from .settings import Settings
from .storage import LocalStorage, make_storage

# Client-supplied fields that would reference server-side paths are never accepted.
FORBIDDEN_FIELDS = {"photo", "timeline_file", "custom_formation", "logo"}
FORBIDDEN_AUDIO = {"music_file", "custom_sounds"}
UPLOAD_TYPES = {
    "photo": (".jpg", ".jpeg", ".png", ".webp", ".bmp"),
    "logo": (".png", ".jpg", ".jpeg", ".webp", ".bmp"),
    "custom_formation": (".json", ".csv", ".png", ".jpg", ".jpeg"),
    "music": (".mp3", ".wav", ".ogg"),
}


class RateLimiter:
    """Small in-memory sliding window limiter (per client IP)."""

    def __init__(self, n: int, seconds: float):
        self.n, self.window = n, seconds
        self.hits = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.time()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.n:
            return False
        q.append(now)
        return True


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    s = settings or Settings()
    os.makedirs(s.data_dir, exist_ok=True)
    integrity.verify()  # refuse to start with a broken installation
    store = JobStore(os.path.join(s.data_dir, "jobs.sqlite3"))
    storage = make_storage(s)
    dispatcher = Dispatcher(store, storage, s)
    limiter = RateLimiter(20, 3600)
    preview_dir = os.path.join(s.data_dir, "previews")
    os.makedirs(preview_dir, exist_ok=True)

    @asynccontextmanager
    async def lifespan(app):
        if s.start_dispatcher:
            dispatcher.start()
        yield
        dispatcher.stop()

    app = FastAPI(title=f"{APP_NAME} Render Service", version=VERSION, lifespan=lifespan,
                  description=f"{COPYRIGHT} Developed by {DEVELOPER}.")
    app.state.store, app.state.dispatcher, app.state.storage, app.state.settings = store, dispatcher, storage, s
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_methods=["GET", "POST", "DELETE"],
                       allow_headers=["*"], max_age=3600)

    def client_id(req: Request) -> str:
        fwd = req.headers.get("x-forwarded-for")
        return (fwd.split(",")[0].strip() if fwd else (req.client.host if req.client else "unknown"))[:64]

    def public(job: dict, req: Request) -> dict:
        out = {k: job[k] for k in ("id", "status", "progress", "stage", "message", "error", "created", "updated")}
        if job["status"] == "queued":
            out["queue_position"] = store.queue_position(job["id"])
        if job["status"] == "done":
            out["video_url"] = str(req.url_for("job_video", job_id=job["id"]))
        return out

    @app.get("/health")
    def health():
        return {"status": "ok", "app": APP_NAME, "version": VERSION, "integrity": "ok"}

    @app.get("/v1/meta")
    def meta():
        return {
            "app": APP_NAME, "version": VERSION, "copyright": COPYRIGHT, "developer": DEVELOPER,
            "github": GITHUB, "website": WEBSITE,
            "limits": {"max_drones": s.max_drones, "max_duration": s.max_duration, "max_long_side": s.max_long_side,
                       "max_fps": s.max_fps, "max_upload_mb": s.max_upload_mb},
            "formations": list(EXTRA_FORMATIONS), "color_profiles": list(COLOR_PROFILES), "bg_modes": list(BG_MODES),
            "quality": list(QUALITY_PRESETS), "themes": list(THEMES), "sounds": list(SOUND_CUES),
        }

    def validate_config(raw: str) -> dict:
        try:
            data = json.loads(raw or "{}")
        except ValueError:
            raise HTTPException(422, "config must be valid JSON")
        if not isinstance(data, dict):
            raise HTTPException(422, "config must be a JSON object")
        bad = FORBIDDEN_FIELDS & set(data)
        audio = data.get("audio") or {}
        if isinstance(audio, dict):
            bad |= FORBIDDEN_AUDIO & set(audio)
        if bad:
            raise HTTPException(422, f"field(s) not allowed: {sorted(bad)} - upload files instead")
        if "custom" in (data.get("formations") or []):
            data["custom_formation"] = "upload"   # placeholder; the worker substitutes the uploaded file
        try:
            cfg = ShowConfig.from_dict(data)
        except DroneShowError as e:
            raise HTTPException(422, str(e))
        except TypeError as e:
            raise HTTPException(422, f"invalid config: {e}")
        w, h = cfg.resolved_size()
        if max(w, h) > s.max_long_side:
            raise HTTPException(422, f"resolution too large: the longest side may be at most {s.max_long_side}px")
        if cfg.resolved_drones() > s.max_drones:
            raise HTTPException(422, f"too many drones: maximum is {s.max_drones}")
        if cfg.fps > s.max_fps:
            raise HTTPException(422, f"fps too high: maximum is {s.max_fps}")
        if cfg.duration is not None and cfg.duration > s.max_duration:
            raise HTTPException(422, f"duration too long: maximum is {s.max_duration:g}s")
        from droneshow.show import build_timeline
        tl = build_timeline(cfg)
        if tl.duration > s.max_duration:
            raise HTTPException(422, f"this show would last {tl.duration:g}s; maximum is {s.max_duration:g}s - "
                                     "choose fewer formations or set a duration")
        d = cfg.to_dict()
        d["width"], d["height"] = w, h
        return d

    async def save_upload(field: str, up: UploadFile, work: str) -> str:
        name = os.path.basename(up.filename or field)
        ext = os.path.splitext(name)[1].lower()
        if ext not in UPLOAD_TYPES[field]:
            raise HTTPException(415, f"{field}: unsupported file type {ext or '(none)'}; "
                                     f"use {', '.join(UPLOAD_TYPES[field])}")
        limit = int(s.max_upload_mb * 1024 * 1024)
        dst = os.path.join(work, f"{field}{ext}")
        size = 0
        with open(dst, "wb") as f:
            while chunk := await up.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"{field} is larger than {s.max_upload_mb:g} MB")
                f.write(chunk)
        if size == 0:
            raise HTTPException(422, f"{field} is empty")
        return dst

    @app.post("/v1/jobs", status_code=202)
    async def create_job(request: Request, photo: UploadFile = File(...), config: str = Form("{}"),
                         logo: Optional[UploadFile] = File(None), custom_formation: Optional[UploadFile] = File(None),
                         music: Optional[UploadFile] = File(None)):
        cid = client_id(request)
        if not limiter.allow(cid):
            raise HTTPException(429, "rate limit reached - try again later")
        if store.active_for(cid) >= s.max_active_per_client:
            raise HTTPException(429, f"you already have {s.max_active_per_client} renders in progress")
        cfg = validate_config(config)
        if "custom" in cfg["formations"] and custom_formation is None:
            raise HTTPException(422, "the custom formation needs a custom_formation file")
        if cfg["timeline_file"]:
            raise HTTPException(422, "timeline_file is not supported by the service")
        with tempfile.TemporaryDirectory() as work:
            files = {"photo": photo, "logo": logo, "custom_formation": custom_formation, "music": music}
            saved = {k: await save_upload(k, v, work) for k, v in files.items() if v is not None}
            try:
                load_image(saved["photo"])
            except DroneShowError as e:
                raise HTTPException(422, str(e))
            jid_inputs = {}
            prefix = f"uploads/{uuid.uuid4().hex}"
            for k, p in saved.items():
                key = f"{prefix}/{os.path.basename(p)}"
                storage.put_file(key, p)
                jid_inputs[k] = key
        jid = store.create(cfg, jid_inputs, cid)
        return public(store.get(jid), request)

    @app.get("/v1/jobs/{job_id}")
    def get_job(job_id: str, request: Request):
        job = store.get(job_id) if len(job_id) == 32 else None
        if not job:
            raise HTTPException(404, "job not found")
        return public(job, request)

    @app.get("/v1/jobs/{job_id}/video", name="job_video")
    def job_video(job_id: str):
        job = store.get(job_id) if len(job_id) == 32 else None
        if not job or job["status"] != "done" or not job["video_key"]:
            raise HTTPException(404, "video not available")
        url = storage.url(job["video_key"])
        if url:
            return RedirectResponse(url, status_code=302)
        assert isinstance(storage, LocalStorage)
        return FileResponse(storage.path(job["video_key"]), media_type="video/mp4",
                            filename=f"drone-show-{job_id[:8]}.mp4")

    @app.delete("/v1/jobs/{job_id}")
    def delete_job(job_id: str):
        job = store.get(job_id) if len(job_id) == 32 else None
        if not job:
            raise HTTPException(404, "job not found")
        if job["status"] in ("queued", "running"):
            store.update(job_id, status="cancelled", stage="cancelled")
            dispatcher.cancel(job_id)
            return {"id": job_id, "status": "cancelled"}
        for key in list(job["inputs"].values()) + ([job["video_key"]] if job["video_key"] else []):
            try:
                storage.delete(key)
            except Exception:
                pass
        store.delete(job_id)
        return {"id": job_id, "status": "deleted"}

    @app.get("/v1/sounds/{cue}.wav")
    def sound_preview(cue: str):
        if cue not in SOUND_CUES:
            raise HTTPException(404, "unknown sound")
        path = os.path.join(preview_dir, f"{cue}.wav")
        if not os.path.isfile(path):
            from droneshow.audio.audio_io import write_wav
            from droneshow.audio.engine import preview_cue
            cfg = AudioConfig(master_volume=1.0, music_volume=1.0, effects_volume=1.0, sample_rate=22050)
            tmp = path + ".tmp"
            write_wav(tmp, preview_cue(cue, cfg, seconds=4.0), cfg.sample_rate)
            os.replace(tmp, path)
        return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "public, max-age=86400"})

    @app.exception_handler(DroneShowError)
    async def ds_error(_, exc: DroneShowError):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.get("/")
    def root():
        return Response(f"{APP_NAME} render service {VERSION} - {COPYRIGHT}\n", media_type="text/plain")

    return app


app = create_app() if os.environ.get("DRONESHOW_NO_AUTOAPP") != "1" else None
