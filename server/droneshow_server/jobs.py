# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Persistent job queue (SQLite) and a dispatcher that runs each render in its own process.

Every render is ``python -m droneshow --config job.json --export out.mp4 --progress-json``,
so the service uses exactly the same engine as the desktop CLI, a crash or timeout only
affects that one job, and progress is streamed back as JSON lines.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from typing import Optional

log = logging.getLogger("droneshow.server")

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, status TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0, stage TEXT,
  message TEXT, error TEXT, client TEXT, config TEXT NOT NULL, inputs TEXT NOT NULL,
  video_key TEXT, created REAL NOT NULL, updated REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status, created);
"""
ACTIVE = ("queued", "running")


class JobStore:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.path = path
        self.lock = threading.Lock()
        with self._db() as db:
            db.executescript(SCHEMA)
            db.execute("PRAGMA journal_mode=WAL")

    def _db(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    def create(self, config: dict, inputs: dict, client: str) -> str:
        jid = uuid.uuid4().hex
        now = time.time()
        with self.lock, self._db() as db:
            db.execute("INSERT INTO jobs (id,status,progress,stage,config,inputs,client,created,updated) "
                       "VALUES (?,?,?,?,?,?,?,?,?)",
                       (jid, "queued", 0.0, "queued", json.dumps(config), json.dumps(inputs), client, now, now))
        return jid

    def get(self, jid: str) -> Optional[dict]:
        with self._db() as db:
            r = db.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["config"] = json.loads(d["config"])
        d["inputs"] = json.loads(d["inputs"])
        return d

    def update(self, jid: str, **kw):
        kw["updated"] = time.time()
        cols = ",".join(f"{k}=?" for k in kw)
        with self.lock, self._db() as db:
            db.execute(f"UPDATE jobs SET {cols} WHERE id=?", (*kw.values(), jid))

    def claim_next(self) -> Optional[dict]:
        with self.lock, self._db() as db:
            r = db.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
            if not r:
                return None
            db.execute("UPDATE jobs SET status='running', stage='starting', updated=? WHERE id=? AND status='queued'",
                       (time.time(), r["id"]))
        return self.get(r["id"])

    def active_for(self, client: str) -> int:
        with self._db() as db:
            return db.execute("SELECT COUNT(*) FROM jobs WHERE client=? AND status IN ('queued','running')",
                              (client,)).fetchone()[0]

    def queue_position(self, jid: str) -> int:
        with self._db() as db:
            r = db.execute("SELECT created FROM jobs WHERE id=?", (jid,)).fetchone()
            if not r:
                return 0
            return db.execute("SELECT COUNT(*) FROM jobs WHERE status='queued' AND created < ?",
                              (r["created"],)).fetchone()[0]

    def requeue_interrupted(self) -> int:
        with self.lock, self._db() as db:
            return db.execute("UPDATE jobs SET status='queued', stage='queued', progress=0 "
                              "WHERE status='running'").rowcount

    def expired(self, ttl_hours: float):
        cutoff = time.time() - ttl_hours * 3600
        with self._db() as db:
            return [dict(r) for r in db.execute("SELECT id, inputs, video_key FROM jobs WHERE updated < ? "
                                                 "AND status NOT IN ('queued','running')", (cutoff,))]

    def delete(self, jid: str):
        with self.lock, self._db() as db:
            db.execute("DELETE FROM jobs WHERE id=?", (jid,))


class Dispatcher:
    def __init__(self, store: JobStore, storage, settings):
        self.store, self.storage, self.s = store, storage, settings
        self.stop_evt = threading.Event()
        self.procs = {}
        self.threads = []

    def start(self):
        n = self.store.requeue_interrupted()
        if n:
            log.info("requeued %d interrupted job(s)", n)
        for i in range(max(1, self.s.workers)):
            th = threading.Thread(target=self._loop, name=f"render-{i}", daemon=True)
            th.start()
            self.threads.append(th)
        th = threading.Thread(target=self._janitor, name="janitor", daemon=True)
        th.start()
        self.threads.append(th)

    def stop(self):
        self.stop_evt.set()
        for p in list(self.procs.values()):
            p.kill()

    def cancel(self, jid: str):
        p = self.procs.get(jid)
        if p:
            p.kill()

    def _loop(self):
        while not self.stop_evt.is_set():
            job = self.store.claim_next()
            if not job:
                self.stop_evt.wait(0.5)
                continue
            try:
                self.run(job)
            except Exception as e:  # never let one job kill the worker
                log.exception("job %s crashed", job["id"])
                self.store.update(job["id"], status="failed", error=f"internal error: {e}", stage="failed")

    def run(self, job: dict):
        jid = job["id"]
        work = tempfile.mkdtemp(prefix=f"droneshow_{jid[:8]}_")
        try:
            cfg = dict(job["config"])
            inputs = job["inputs"]
            local = {}
            for field_name, key in inputs.items():
                dst = os.path.join(work, os.path.basename(key))
                self.storage.fetch(key, dst)
                local[field_name] = dst
            cfg["photo"] = local.get("photo")
            if "logo" in local:
                cfg["logo"] = local["logo"]
            if "custom_formation" in local:
                cfg["custom_formation"] = local["custom_formation"]
            if "music" in local:
                cfg.setdefault("audio", {})["music_file"] = local["music"]
            cfg_path = os.path.join(work, "config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(cfg, f)
            out = os.path.join(work, "show.mp4")
            cmd = [sys.executable, "-m", "droneshow", "--config", cfg_path, "--export", out, "--progress-json"]
            import droneshow
            pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(droneshow.__file__)))
            pp = os.pathsep.join(p for p in (pkg_root, os.environ.get("PYTHONPATH", "")) if p)
            env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", PYTHONUNBUFFERED="1",
                       PYTHONPATH=pp)
            errf = open(os.path.join(work, "stderr.log"), "w+", encoding="utf-8", errors="replace")
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errf, text=True, env=env, cwd=work)
            self.procs[jid] = proc
            timed_out = threading.Event()

            def kill():
                timed_out.set()
                proc.kill()
            killer = threading.Timer(self.s.job_timeout, kill)
            killer.start()
            last_err = None
            last_write = 0.0
            try:
                for line in proc.stdout:
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        continue
                    kind = ev.get("event")
                    if kind == "progress":
                        now = time.time()
                        if now - last_write > 0.5 or ev.get("progress", 0) >= 1:
                            self.store.update(jid, progress=float(ev["progress"]), stage=ev.get("stage"))
                            last_write = now
                    elif kind == "status":
                        self.store.update(jid, message=str(ev.get("message"))[:500])
                    elif kind == "error":
                        last_err = ev.get("message")
                proc.wait()
            finally:
                killer.cancel()
                self.procs.pop(jid, None)
            errf.seek(0)
            stderr = errf.read()
            errf.close()
            current = self.store.get(jid)
            if current is None or current["status"] == "cancelled":
                return
            if proc.returncode != 0 or not os.path.isfile(out):
                if timed_out.is_set():
                    msg = f"render timed out after {self.s.job_timeout} s"
                else:
                    msg = last_err or stderr.strip()[-500:] or f"render exited with code {proc.returncode}"
                self.store.update(jid, status="failed", error=msg, stage="failed")
                return
            key = f"videos/{jid}.mp4"
            self.store.update(jid, stage="uploading", progress=0.99)
            self.storage.put_file(key, out)
            self.store.update(jid, status="done", progress=1.0, stage="done", video_key=key)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def _janitor(self):
        while not self.stop_evt.wait(600):
            try:
                for j in self.store.expired(self.s.job_ttl_hours):
                    for key in list(json.loads(j["inputs"]).values()) + ([j["video_key"]] if j["video_key"] else []):
                        try:
                            self.storage.delete(key)
                        except Exception:
                            pass
                    self.store.delete(j["id"])
            except Exception:
                log.exception("cleanup failed")
