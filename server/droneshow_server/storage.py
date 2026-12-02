# Drone Show
# Copyright (c) 2026 Sameer Ahmad Ansari.
# Developed by Sameer Ahmad.
# GitHub: https://github.com/sameerahmad005
# All rights reserved.
"""Object storage for uploads and rendered videos.

* ``LocalStorage`` - files on disk, served by the API itself (free; default for development).
* ``S3Storage``    - any S3-compatible store (AWS S3, Cloudflare R2, Backblaze B2, MinIO,
  Supabase Storage S3 endpoint). Downloads use short-lived presigned URLs. Credentials come
  from the standard ``AWS_ACCESS_KEY_ID`` / ``AWS_SECRET_ACCESS_KEY`` environment variables.
"""
from __future__ import annotations

import os
import re
import shutil
from typing import Optional

_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,200}$")


def _check_key(key: str):
    if not _KEY.match(key) or ".." in key:
        raise ValueError(f"invalid storage key {key!r}")


class LocalStorage:
    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        os.makedirs(self.root, exist_ok=True)

    def path(self, key: str) -> str:
        _check_key(key)
        p = os.path.abspath(os.path.join(self.root, key))
        if not p.startswith(self.root + os.sep):
            raise ValueError("key escapes storage root")
        return p

    def put_file(self, key: str, src: str):
        dst = self.path(key)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)

    def fetch(self, key: str, dst: str):
        shutil.copyfile(self.path(key), dst)

    def exists(self, key: str) -> bool:
        return os.path.isfile(self.path(key))

    def url(self, key: str) -> Optional[str]:
        return None  # served through the API

    def delete(self, key: str):
        try:
            os.remove(self.path(key))
        except FileNotFoundError:
            pass


class S3Storage:
    def __init__(self, bucket: str, endpoint: str = "", region: str = "auto", url_ttl: int = 3600):
        try:
            import boto3
        except ImportError as e:
            raise RuntimeError("S3 storage needs boto3 (pip install boto3)") from e
        if not bucket:
            raise RuntimeError("DRONESHOW_S3_BUCKET is not set")
        self.bucket, self.ttl = bucket, url_ttl
        self.s3 = boto3.client("s3", endpoint_url=endpoint or None, region_name=region or None)

    def put_file(self, key: str, src: str):
        _check_key(key)
        ctype = "video/mp4" if key.endswith(".mp4") else "application/octet-stream"
        self.s3.upload_file(src, self.bucket, key, ExtraArgs={"ContentType": ctype})

    def fetch(self, key: str, dst: str):
        _check_key(key)
        self.s3.download_file(self.bucket, key, dst)

    def exists(self, key: str) -> bool:
        try:
            self.s3.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False

    def url(self, key: str) -> Optional[str]:
        return self.s3.generate_presigned_url("get_object", Params={
            "Bucket": self.bucket, "Key": key,
            "ResponseContentDisposition": 'attachment; filename="drone-show.mp4"'}, ExpiresIn=self.ttl)

    def delete(self, key: str):
        self.s3.delete_object(Bucket=self.bucket, Key=key)


def make_storage(settings):
    if settings.storage == "s3":
        return S3Storage(settings.s3_bucket, settings.s3_endpoint, settings.s3_region, settings.s3_url_ttl)
    return LocalStorage(os.path.join(settings.data_dir, "objects"))
