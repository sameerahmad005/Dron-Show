# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Integrity verification for essential packaged assets.

``assets/MANIFEST.json`` lists SHA-256 digests of files the application needs at run time.
At start-up the engine verifies them and stops with a clear :class:`IntegrityError` if one is
missing or corrupted (for example an interrupted download or a broken package).

This is a corruption check, not DRM: it never deletes, disables or phones home, and it
does not hash source code, so editing comments or code never trips it.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from typing import Dict, Optional

from .errors import IntegrityError

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
ASSET_DIR = os.path.join(PKG_DIR, "assets")
MANIFEST = os.path.join(ASSET_DIR, "MANIFEST.json")
ESSENTIAL = ("logo.png", "NOTICE.txt")


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(asset_dir: str = ASSET_DIR, manifest: str = MANIFEST) -> Dict[str, str]:
    files = {name: sha256(os.path.join(asset_dir, name)) for name in ESSENTIAL}
    with open(manifest, "w", encoding="utf-8") as f:
        json.dump({"algorithm": "sha256", "files": files}, f, indent=2, sort_keys=True)
        f.write("\n")
    return files


def verify(asset_dir: str = ASSET_DIR, manifest: Optional[str] = None) -> Dict[str, str]:
    """Return {file: "ok"}; raise IntegrityError listing every missing/corrupted asset."""
    manifest = manifest or os.path.join(asset_dir, "MANIFEST.json")
    if not os.path.isfile(manifest):
        raise IntegrityError(f"Integrity manifest missing ({manifest}). The installation is incomplete - "
                             "reinstall Drone Show.", missing=["MANIFEST.json"])
    try:
        with open(manifest, encoding="utf-8") as f:
            data = json.load(f)
        files = data["files"]
        if data.get("algorithm") != "sha256" or not isinstance(files, dict):
            raise ValueError("unsupported manifest")
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise IntegrityError(f"Integrity manifest is unreadable: {e}", corrupted=["MANIFEST.json"]) from e
    missing, corrupted = [], []
    for name, digest in files.items():
        p = os.path.join(asset_dir, name)
        if not os.path.isfile(p):
            missing.append(name)
        elif sha256(p) != digest:
            corrupted.append(name)
    if missing or corrupted:
        parts = []
        if missing:
            parts.append("missing: " + ", ".join(missing))
        if corrupted:
            parts.append("corrupted: " + ", ".join(corrupted))
        raise IntegrityError("Essential application assets failed the integrity check (" + "; ".join(parts) +
                             "). Reinstall Drone Show or restore the original files.", missing, corrupted)
    return {name: "ok" for name in files}


if __name__ == "__main__":  # python -m droneshow.integrity build
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        print(json.dumps(build_manifest(), indent=2))
    else:
        print(json.dumps(verify(), indent=2))
