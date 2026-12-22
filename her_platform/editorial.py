"""Local-first HER editorial approval and immutable revision lifecycle."""
from __future__ import annotations
import hashlib, json, re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PILLARS = {"heritage", "wisdom", "branding"}
class EditorialError(ValueError): pass

def _now(): return datetime.now(timezone.utc).isoformat()
def _sha(path: Path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()

def validate_content(data: Any, package_dir: Path) -> list[str]:
    """Validate the HER editorial contract and referenced local assets."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["Content root must be an object"]

    required = ("schema_version", "content_id", "revision", "pillar",
                "editorial", "sources", "claims", "slides")
    for field in required:
        if field not in data:
            errors.append(f"Missing required field: {field}")
    if data.get("schema_version") != "1.0":
        errors.append("schema_version must be 1.0")

    content_id = data.get("content_id")
    if not isinstance(content_id, str) or not re.fullmatch(r"HER-[A-Z0-9-]+", content_id):
        errors.append("content_id must use HER-... format")
    revision = data.get("revision")
    if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
        errors.append("revision must be a positive integer")
    pillar = data.get("pillar")
    if not isinstance(pillar, str) or pillar not in PILLARS:
        errors.append("pillar must be heritage, wisdom or branding")

    editorial = data.get("editorial")
    if not isinstance(editorial, dict):
        errors.append("editorial must be an object")
    else:
        for field in ("title", "central_thesis", "summary"):
            if not isinstance(editorial.get(field), str) or not editorial[field].strip():
                errors.append(f"editorial requires non-empty {field}")

    source_ids: set[str] = set()
    sources = data.get("sources")
    if not isinstance(sources, list) or not sources:
        errors.append("sources must be a non-empty list")
    else:
        for index, source in enumerate(sources, 1):
            if not isinstance(source, dict):
                errors.append(f"Source {index} must be an object")
                continue
            source_id, title = source.get("source_id"), source.get("title")
            reference = source.get("url") or source.get("document_ref")
            if not isinstance(source_id, str) or not source_id.strip():
                errors.append(f"Source {index} requires a non-empty source_id")
            else:
                if source_id in source_ids:
                    errors.append(f"Duplicate source_id: {source_id}")
                source_ids.add(source_id)
            if not isinstance(title, str) or not title.strip():
                errors.append(f"Source {index} requires a non-empty title")
            if not isinstance(reference, str) or not reference.strip():
                errors.append(f"Source {index} requires a non-empty url or document_ref")

    claim_ids: set[str] = set()
    claims = data.get("claims")
    if not isinstance(claims, list) or not claims:
        errors.append("claims must be a non-empty list")
    else:
        for index, claim in enumerate(claims, 1):
            if not isinstance(claim, dict):
                errors.append(f"Claim {index} must be an object")
                continue
            claim_id, claim_text = claim.get("claim_id"), claim.get("text")
            if not isinstance(claim_id, str) or not claim_id.strip():
                errors.append(f"Claim {index} requires a non-empty claim_id")
                continue
            if claim_id in claim_ids:
                errors.append(f"Duplicate claim_id: {claim_id}")
            claim_ids.add(claim_id)
            if not isinstance(claim_text, str) or not claim_text.strip():
                errors.append(f"Claim {claim_id} requires non-empty text")
            linked = claim.get("source_ids")
            if not isinstance(linked, list) or not linked:
                errors.append(f"Claim {claim_id} has no supporting source_ids")
            elif any(not isinstance(source_id, str) or source_id not in source_ids for source_id in linked):
                errors.append(f"Claim {claim_id} references an unknown source")
            status = claim.get("status")
            if not isinstance(status, str) or status not in {"supported", "interpretation", "needs_review"}:
                errors.append(f"Claim {claim_id} has invalid status")
            elif status == "needs_review":
                errors.append(f"Claim {claim_id} still needs review")

    slides = data.get("slides")
    if not isinstance(slides, list) or not slides:
        errors.append("slides must be a non-empty list")
    else:
        for index, slide in enumerate(slides, 1):
            if not isinstance(slide, dict):
                errors.append(f"Slide {index} must be an object")
                continue
            number = slide.get("slide_number")
            if isinstance(number, bool) or number != index:
                errors.append("Slide numbers must be contiguous and ordered from 1")
            for field in ("headline", "body"):
                if not isinstance(slide.get(field), str) or not slide[field].strip():
                    errors.append(f"Slide {index} requires non-empty {field}")
            linked_claims = slide.get("claim_ids", [])
            if not isinstance(linked_claims, list) or any(
                not isinstance(claim_id, str) or claim_id not in claim_ids
                for claim_id in linked_claims
            ):
                errors.append(f"Slide {index} references an unknown claim")
            asset = slide.get("asset")
            if asset is not None:
                if not isinstance(asset, str) or not asset.strip():
                    errors.append(f"Slide {index} asset must be a relative path")
                else:
                    asset_path = Path(asset)
                    if asset_path.is_absolute() or ".." in asset_path.parts:
                        errors.append(f"Slide {index} asset path is unsafe")
                    elif not (package_dir / asset_path).is_file():
                        errors.append(f"Slide {index} asset is missing: {asset}")

    return errors

def snapshot(content_path: Path, visual_dir: Path | None = None):
    data=json.loads(content_path.read_text(encoding='utf-8')); assets=[]
    for slide in data.get('slides',[]):
        asset=slide.get('asset')
        if asset:
            p=content_path.parent/asset
            if not p.is_file(): raise EditorialError(f'Missing asset: {asset}')
            assets.append({'path':asset,'sha256':_sha(p),'bytes':p.stat().st_size})
    rendered=[]
    if visual_dir is not None:
        visual_dir=Path(visual_dir)
        files=sorted(p for p in visual_dir.glob('slide-*.jpg') if p.is_file())
        if not files: raise EditorialError(f'No rendered slide JPEGs found in {visual_dir}')
        for p in files:
            rendered.append({'name':p.name,'sha256':_sha(p),'bytes':p.stat().st_size})
    return {'content_sha256':_sha(content_path),'assets':assets,'rendered_visuals':rendered}

class EditorialLifecycle:
    def __init__(self, package_dir: Path):
        self.package_dir=Path(package_dir); self.content_path=self.package_dir/'content.json'; self.state_path=self.package_dir/'lifecycle.json'
    def load_content(self):
        if not self.content_path.is_file(): raise EditorialError('content.json not found')
        try: return json.loads(self.content_path.read_text(encoding='utf-8'))
        except json.JSONDecodeError as e: raise EditorialError(f'Invalid content JSON: {e}') from e
    def validate(self): return validate_content(self.load_content(),self.package_dir)
    def load_state(self):
        d=self.load_content()
        if self.state_path.exists():
            state=json.loads(self.state_path.read_text(encoding='utf-8'))
            if state.get('content_id') != d.get('content_id') or state.get('revision') != d.get('revision'):
                raise EditorialError('Lifecycle identity/revision does not match content.json; create a new revision lifecycle')
            return state
        return {'content_id':d['content_id'],'revision':d['revision'],'status':'draft','events':[]}
    def _save(self,state): self.state_path.write_text(json.dumps(state,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    def approve_content(self,reviewer,note=''):
        errors=self.validate()
        if errors: raise EditorialError('Content validation failed: '+'; '.join(errors))
        state=self.load_state()
        if state['status'] not in {'draft','rejected'}: raise EditorialError(f"Cannot content-approve from {state['status']}")
        state.update(status='content_approved',content_approval={'reviewer':reviewer,'note':note,'at':_now()})
        state['events'].append({'event':'content_approved','reviewer':reviewer,'at':_now()}); self._save(state); return state
    def approve_visual(self,reviewer,note='',visual_dir=None):
        state=self.load_state()
        if state['status']!='content_approved': raise EditorialError('Visual approval requires content_approved state')
        if visual_dir is None: raise EditorialError('Visual approval requires --visual-dir pointing to rendered ready_slides')
        errors=self.validate()
        if errors: raise EditorialError('Content validation failed: '+'; '.join(errors))
        frozen=snapshot(self.content_path,visual_dir)
        state.update(status='visual_approved',visual_approval={'reviewer':reviewer,'note':note,'at':_now(),'snapshot':frozen})
        state['events'].append({'event':'visual_approved','reviewer':reviewer,'at':_now(),'rendered_visual_count':len(frozen['rendered_visuals'])}); self._save(state); return state
    def verify_frozen(self,visual_dir=None):
        state=self.load_state()
        if state.get('status')!='visual_approved': return False
        approved=state.get('visual_approval',{}).get('snapshot',{})
        if not approved.get('rendered_visuals') or visual_dir is None: return False
        return approved==snapshot(self.content_path,visual_dir)
    def reject(self,reviewer,note):
        state=self.load_state()
        if state['status'] not in {'draft','content_approved'}: raise EditorialError(f"Cannot reject from {state['status']}")
        state.update(status='rejected',rejection={'reviewer':reviewer,'note':note,'at':_now()})
        state['events'].append({'event':'rejected','reviewer':reviewer,'note':note,'at':_now()}); self._save(state); return state
    def status(self):
        state=self.load_state(); state['frozen_snapshot_valid']=self.verify_frozen() if state['status']=='visual_approved' else None; return state
