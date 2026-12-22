"""HER runtime API: health plus authenticated, side-effect-free operations."""
import os
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from her_platform.runtime_api import require_runtime_token, validate_content_payload

app = FastAPI(title="HER Publisher Runtime", version="3.8.0")


class ContentValidationRequest(BaseModel):
    content: dict[str, Any] = Field(description="HER content schema v1.0 object")


@app.get("/health/live")
def live():
    return {"status": "ok", "service": "her-publisher"}


@app.get("/health/ready")
def ready():
    required = (
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
        "R2_ACCOUNT_ID",
        "R2_ACCESS_KEY_ID",
        "R2_SECRET_ACCESS_KEY",
        "R2_BUCKET_NAME",
    )
    configured = [name for name in required if bool(os.getenv(name, "").strip())]
    missing = [name for name in required if name not in configured]
    return {
        "status": "ready" if not missing else "configuration_required",
        "configured": configured,
        "missing": missing,
        "publishing_enabled": False,
        "runtime_api_auth_configured": bool(os.getenv("HER_RUNTIME_API_TOKEN", "").strip()),
    }


@app.post("/v1/validate-content", dependencies=[Depends(require_runtime_token)])
def validate_content(request: ContentValidationRequest):
    """Validate schema and editorial references; never writes, uploads, or publishes."""
    result = validate_content_payload(request.content)
    if not result["valid"]:
        return {"status": "invalid", **result}
    return {"status": "valid", **result}
