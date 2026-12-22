"""Safe, side-effect-free runtime operations exposed by the HER API."""
from __future__ import annotations

import hmac
import os
from typing import Any

from fastapi import Header, HTTPException

from .editorial import validate_content


def require_runtime_token(authorization: str | None = Header(default=None)) -> None:
    """Require a bearer token; never accept an unset production token."""
    expected = os.getenv("HER_RUNTIME_API_TOKEN", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="Runtime API authentication is not configured")
    scheme, _, supplied = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")


def validate_content_payload(content: Any) -> dict[str, Any]:
    """Validate a HER content object without filesystem or external side effects."""
    errors = validate_content(content, package_dir=_NoAssetsDirectory())
    return {
        "valid": not errors,
        "content_id": content.get("content_id") if isinstance(content, dict) else None,
        "revision": content.get("revision") if isinstance(content, dict) else None,
        "pillar": content.get("pillar") if isinstance(content, dict) else None,
        "slide_count": len(content.get("slides", [])) if isinstance(content, dict) and isinstance(content.get("slides"), list) else 0,
        "errors": errors,
    }


class _NoAssetsDirectory:
    """Path-like sentinel: asset-bearing content is rejected unless assets are mounted."""
    def __truediv__(self, value: str):
        from pathlib import Path
        return Path("/__her_runtime_assets_unavailable__") / value
