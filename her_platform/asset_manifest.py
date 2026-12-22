"""Revisioned visual asset manifests and deterministic R2 object keys."""
from __future__ import annotations
import hashlib, json
from pathlib import Path
from typing import Iterable

def revision_prefix(content_id: str, revision: int) -> str:
    content_id=content_id.strip().upper()
    if not content_id.startswith("HER-") or "/" in content_id or revision < 1:
        raise ValueError("Expected HER content ID and positive revision")
    return f"plates/{content_id}/revisions/{revision:04d}"

def slide_key(content_id: str, revision: int, slide_number: int) -> str:
    if not 1 <= slide_number <= 20: raise ValueError("Slide number must be between 1 and 20")
    return f"{revision_prefix(content_id, revision)}/slides/slide-{slide_number:03d}.jpg"

def sha256_file(path: Path) -> str:
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024), b""): h.update(chunk)
    return h.hexdigest()

def build_manifest(content_id: str, revision: int, assets: Iterable[dict]) -> dict:
    ordered=sorted(list(assets), key=lambda x:x["slide_number"])
    if not ordered or [x["slide_number"] for x in ordered] != list(range(1,len(ordered)+1)):
        raise ValueError("Manifest slides must be non-empty and contiguous from 1")
    return {"manifest_version":"1.0","content_id":content_id,"revision":revision,
            "storage_model":"immutable-revision","slides":[{k:x[k] for k in ("slide_number","object_key","url","sha256","size_bytes")} for x in ordered]}

def write_manifest(path: Path, manifest: dict) -> None:
    Path(path).write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
