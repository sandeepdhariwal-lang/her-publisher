"""Asset-store adapters. No credentials are loaded from source files."""
from __future__ import annotations

import hashlib
import mimetypes
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from .contracts import StoredAsset


def _safe_key(key: str) -> str:
    path = PurePosixPath(key)
    if not key or path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise ValueError("Asset key must be a safe relative object key")
    return str(path)


def _digest(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


class LocalFilesystemAssetStore:
    """Deterministic local adapter for tests and offline preparation."""

    def __init__(self, root: Path, public_base_url: str = "https://assets.invalid"):
        self.root = Path(root)
        self.public_base_url = public_base_url.rstrip("/")

    def put_file(self, source: Path, key: str, content_type: str) -> StoredAsset:
        source = Path(source)
        if not source.is_file():
            raise FileNotFoundError(source)
        key = _safe_key(key)
        destination = self.root / key
        destination.parent.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        if destination.exists() and destination.read_bytes() != data:
            raise FileExistsError(f"Immutable asset key already contains different bytes: {key}")
        if not destination.exists():
            destination.write_bytes(data)
        size, digest = _digest(destination)
        url = f"{self.public_base_url}/{quote(key, safe='/')}"
        return StoredAsset(key, url, content_type, size, digest)


class R2AssetStore:
    """Cloudflare R2 adapter using an injected boto3 S3-compatible client."""

    def __init__(self, client, bucket: str, public_base_url: str,
                 cache_control: str = "public, max-age=31536000, immutable"):
        if not bucket or not public_base_url:
            raise ValueError("R2 bucket and public base URL are required")
        self.client = client
        self.bucket = bucket
        self.public_base_url = public_base_url.rstrip("/")
        self.cache_control = cache_control

    def put_file(self, source: Path, key: str, content_type: str) -> StoredAsset:
        source = Path(source)
        if not source.is_file():
            raise FileNotFoundError(source)
        key = _safe_key(key)
        size, digest = _digest(source)
        # Immutable revision key: reuse identical content, refuse different bytes.
        try:
            existing = self.client.head_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            response = getattr(exc, "response", {}) or {}
            code = str(response.get("Error", {}).get("Code", ""))
            status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code not in {"404", "NoSuchKey", "NotFound"} and status != 404:
                raise
            existing = None
        if existing is not None:
            if (existing.get("Metadata") or {}).get("sha256") != digest:
                raise FileExistsError(f"Immutable R2 key already exists with different content: {key}")
        else:
            self.client.upload_file(
                str(source), self.bucket, key,
                ExtraArgs={"ContentType": content_type, "CacheControl": self.cache_control,
                           "Metadata": {"sha256": digest}},
            )
        url = f"{self.public_base_url}/{quote(key, safe='/')}"
        return StoredAsset(key, url, content_type, size, digest)


def infer_content_type(path: Path) -> str:
    return mimetypes.guess_type(str(path))[0] or "application/octet-stream"
