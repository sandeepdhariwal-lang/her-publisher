"""Versioned HER content-package manifest utilities.

This module is intentionally independent of Supabase and publishing providers.
It defines the local, ordered asset contract used by HER production workflows.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
MAX_PACKAGE_SLIDES = 20
SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


class PackageValidationError(ValueError):
    """Raised when a HER content package is malformed."""


def _safe_asset_name(value: Any, index: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PackageValidationError(f"Slide {index}: file must be a non-empty string")
    name = value.strip()
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or len(path.parts) != 1:
        raise PackageValidationError(f"Slide {index}: file must be a local filename")
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise PackageValidationError(f"Slide {index}: unsupported file type {path.suffix}")
    return name


def validate_package(data: Any, package_dir: Path | None = None) -> dict:
    if not isinstance(data, dict):
        raise PackageValidationError("Package root must be a JSON object")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise PackageValidationError(f"schema_version must be {SCHEMA_VERSION}")

    content_id = data.get("content_id")
    if not isinstance(content_id, str) or not re.fullmatch(r"HER-[A-Z0-9-]+", content_id):
        raise PackageValidationError("content_id must use the HER-... format")

    revision = data.get("revision")
    if not isinstance(revision, int) or revision < 1:
        raise PackageValidationError("revision must be a positive integer")

    slides = data.get("slides")
    if not isinstance(slides, list) or not 1 <= len(slides) <= MAX_PACKAGE_SLIDES:
        raise PackageValidationError(f"slides must contain 1 to {MAX_PACKAGE_SLIDES} items")

    normalized = []
    for expected_index, slide in enumerate(slides, 1):
        if not isinstance(slide, dict):
            raise PackageValidationError(f"Slide {expected_index}: entry must be an object")
        if slide.get("index") != expected_index:
            raise PackageValidationError("Slide indexes must be contiguous and ordered from 1")
        filename = _safe_asset_name(slide.get("file"), expected_index)
        if package_dir is not None and not (package_dir / filename).is_file():
            raise PackageValidationError(f"Slide {expected_index}: missing asset {filename}")
        item = {"index": expected_index, "file": filename}
        for optional in ("role", "alt_text"):
            value = slide.get(optional)
            if value is not None:
                if not isinstance(value, str):
                    raise PackageValidationError(f"Slide {expected_index}: {optional} must be text")
                item[optional] = value
        normalized.append(item)

    result = {
        "schema_version": SCHEMA_VERSION,
        "content_id": content_id,
        "revision": revision,
        "slides": normalized,
    }
    for field in ("title", "format", "pillar", "caption"):
        value = data.get(field)
        if value is not None:
            if not isinstance(value, str):
                raise PackageValidationError(f"{field} must be text")
            result[field] = value
    return result


def load_package(package_dir: Path) -> dict | None:
    manifest = package_dir / "package.json"
    if not manifest.exists():
        return None
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PackageValidationError(f"Invalid JSON in {manifest}: {exc}") from exc
    return validate_package(data, package_dir)


def discover_slides(plate_dir: Path) -> list[Path]:
    """Return ordered slide paths from package.json or legacy slide-N files."""
    package = load_package(plate_dir)
    if package:
        return [plate_dir / slide["file"] for slide in package["slides"]]

    found = []
    index = 1
    while True:
        matches = sorted(
            path for path in plate_dir.glob(f"slide-{index}.*")
            if path.suffix.lower() in SUPPORTED_EXTENSIONS
        )
        if not matches:
            break
        found.append(matches[0])
        index += 1
    if not found:
        raise FileNotFoundError(f"No slide assets found in {plate_dir}")
    return found


def create_package(content_id: str, files: list[str], revision: int = 1,
                   title: str | None = None, content_format: str = "carousel") -> dict:
    data = {
        "schema_version": SCHEMA_VERSION,
        "content_id": content_id,
        "revision": revision,
        "format": content_format,
        "slides": [
            {"index": index, "file": filename}
            for index, filename in enumerate(files, 1)
        ],
    }
    if title:
        data["title"] = title
    return validate_package(data)
