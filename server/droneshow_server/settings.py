# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Render-service settings, read from environment variables (no secrets in code)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List


def _env(name, default, cast=str):
    v = os.environ.get(name)
    return default if v is None or v == "" else cast(v)


@dataclass
class Settings:
    data_dir: str = field(default_factory=lambda: _env("DRONESHOW_DATA_DIR",
                                                       os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")))
    cors_origins: List[str] = field(default_factory=lambda: [o.strip() for o in _env(
        "DRONESHOW_CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()])
    max_upload_mb: float = field(default_factory=lambda: _env("DRONESHOW_MAX_UPLOAD_MB", 15.0, float))
    max_drones: int = field(default_factory=lambda: _env("DRONESHOW_MAX_DRONES", 12000, int))
    max_duration: float = field(default_factory=lambda: _env("DRONESHOW_MAX_DURATION", 60.0, float))
    max_long_side: int = field(default_factory=lambda: _env("DRONESHOW_MAX_LONG_SIDE", 1920, int))
    max_fps: int = field(default_factory=lambda: _env("DRONESHOW_MAX_FPS", 60, int))
    workers: int = field(default_factory=lambda: _env("DRONESHOW_WORKERS", 1, int))
    job_timeout: int = field(default_factory=lambda: _env("DRONESHOW_JOB_TIMEOUT", 1800, int))
    job_ttl_hours: float = field(default_factory=lambda: _env("DRONESHOW_JOB_TTL_HOURS", 24.0, float))
    max_active_per_client: int = field(default_factory=lambda: _env("DRONESHOW_MAX_ACTIVE_PER_CLIENT", 2, int))
    storage: str = field(default_factory=lambda: _env("DRONESHOW_STORAGE", "local"))   # local | s3
    s3_bucket: str = field(default_factory=lambda: _env("DRONESHOW_S3_BUCKET", ""))
    s3_endpoint: str = field(default_factory=lambda: _env("DRONESHOW_S3_ENDPOINT_URL", ""))
    s3_region: str = field(default_factory=lambda: _env("DRONESHOW_S3_REGION", "auto"))
    s3_url_ttl: int = field(default_factory=lambda: _env("DRONESHOW_S3_URL_TTL", 3600, int))
    start_dispatcher: bool = field(default_factory=lambda: _env("DRONESHOW_START_DISPATCHER", "1") == "1")
