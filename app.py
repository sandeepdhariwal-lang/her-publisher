"""Minimal HER runtime health API. It exposes no publishing or mutation endpoint."""
import os

from fastapi import FastAPI

app = FastAPI(title="HER Publisher Runtime", version="3.7.0")


@app.get("/health/live")
def live():
    return {"status": "ok", "service": "her-publisher"}


@app.get("/health/ready")
def ready():
    # Credentials are intentionally not returned. This checks configuration presence only.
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
    }
