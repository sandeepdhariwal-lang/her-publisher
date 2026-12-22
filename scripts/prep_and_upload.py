import argparse
import io
import os
import sys
from pathlib import Path

import boto3
import httpx
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from her_platform.storage import R2AssetStore
from her_platform.asset_manifest import build_manifest, revision_prefix, slide_key, sha256_file, write_manifest
from her_platform.editorial import EditorialLifecycle, EditorialError
import json
from PIL import Image, ImageCms, ImageOps
from her_content_package import discover_slides

TARGET_SIZE = (1080, 1350)
MAX_BYTES = 8 * 1024 * 1024  # 8 MB Instagram Graph API limit


def to_srgb(img: Image.Image) -> Image.Image:
    icc = img.info.get("icc_profile")
    if icc:
        try:
            src_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            dst_profile = ImageCms.createProfile("sRGB")
            return ImageCms.profileToProfile(img, src_profile, dst_profile, outputMode="RGB")
        except Exception:
            pass
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, (244, 243, 239))
        bg.paste(img, mask=img.split()[-1])
        return bg
    return img.convert("RGB")


def find_slide_files(plate_dir: Path) -> list[Path]:
    """Use an explicit package manifest when present; retain legacy discovery."""
    return discover_slides(plate_dir)


def save_jpeg_under_limit(img: Image.Image, out_path: Path) -> int:
    quality = 90
    while quality >= 65:
        buf = io.BytesIO()
        img.save(
            buf,
            format="JPEG",
            quality=quality,
            optimize=True,
            progressive=True,
            subsampling=0,
        )
        data = buf.getvalue()
        if len(data) <= MAX_BYTES or quality == 65:
            out_path.write_bytes(data)
            return len(data)
        quality -= 5
    raise RuntimeError(f"Could not compress {out_path} below 8 MB")


def build_r2_client():
    account_id = os.environ["R2_ACCOUNT_ID"].strip()
    return boto3.client(
        "s3",
        endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"].strip(),
        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"].strip(),
        region_name="auto",
    )


def update_supabase_urls(plate_id: str, urls: dict[str, str]) -> None:
    supabase_url = os.environ["SUPABASE_URL"].strip().rstrip("/")
    service_key = os.environ["SUPABASE_SERVICE_ROLE_KEY"].strip()
    endpoint = f"{supabase_url}/rest/v1/her_plates?id=eq.{plate_id}"
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    with httpx.Client(timeout=20.0) as client:
        resp = client.patch(endpoint, headers=headers, json=urls)
        resp.raise_for_status()
        rows = resp.json()
        if not rows:
            raise RuntimeError(f"No row updated in her_plates for id={plate_id}")


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Prep 4:5 JPEGs, upload to R2, sync Supabase")
    parser.add_argument("plate_id", help="e.g. HER-08")
    parser.add_argument("--dry-run", action="store_true", help="Convert locally only; skip R2 and Supabase")
    parser.add_argument("--revision", type=int, default=None, help="Immutable revision; defaults to package.json revision")
    parser.add_argument("--approval-package", default=None, help="Canonical editorial package directory (default: raw_slides/<HER-ID>)")
    args = parser.parse_args()

    plate_id = args.plate_id.strip().upper()
    package_path = Path("raw_slides") / plate_id / "package.json"
    package = json.loads(package_path.read_text(encoding="utf-8")) if package_path.is_file() else {}
    revision = args.revision if args.revision is not None else int(package.get("revision", 1))
    if revision < 1: raise ValueError("Revision must be >= 1")
    slug_dir = plate_id.lower()
    raw_dir = Path("raw_slides") / plate_id
    out_dir = Path("ready_slides") / plate_id
    out_dir.mkdir(parents=True, exist_ok=True)

    raw_slides = find_slide_files(raw_dir)
    # The current public.her_plates contract and publisher still expose four URL
    # columns. Local preparation is variable-length; remote sync stays guarded
    # until a separately approved database migration expands that contract.
    if not args.dry_run and len(raw_slides) != 4:
        raise RuntimeError(
            f"Found {len(raw_slides)} slides. Local preparation supports 1-20, "
            "but live Supabase sync/publishing still requires exactly 4 until "
            "the legacy her_plates schema is migrated. Use --dry-run for local prep."
        )
    # Render locally first. No remote write is possible until the exact output
    # JPEGs have an explicit visual approval snapshot.
    rendered = []
    for idx, src_path in enumerate(raw_slides, start=1):
        with Image.open(src_path) as im:
            im = ImageOps.exif_transpose(im)
            im = to_srgb(im)
            fitted = ImageOps.fit(
                im, TARGET_SIZE, method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5),
            )
        out_file = out_dir / f"slide-{idx}.jpg"
        size_bytes = save_jpeg_under_limit(fitted, out_file)
        rendered.append((idx, out_file, size_bytes))

    approval_package = Path(args.approval_package) if args.approval_package else raw_dir
    if not args.dry_run:
        try:
            lifecycle = EditorialLifecycle(approval_package)
            state = lifecycle.status()
            if state.get("status") != "visual_approved":
                raise RuntimeError(
                    f"Asset promotion blocked: editorial state is {state.get('status')}; "
                    "visual_approved is required."
                )
            if not lifecycle.verify_frozen(out_dir):
                raise RuntimeError(
                    "Asset promotion blocked: rendered visuals/content do not match "
                    "the approved SHA-256 snapshot. Re-review and approve this revision."
                )
            if state.get("revision") != revision or state.get("content_id") != plate_id:
                raise RuntimeError("Asset promotion blocked: approval identity/revision mismatch.")
        except EditorialError as exc:
            raise RuntimeError(f"Asset promotion blocked: {exc}") from exc

    asset_store = None
    if not args.dry_run:
        bucket = os.environ["R2_BUCKET_NAME"].strip()
        public_base = os.environ["R2_PUBLIC_BASE_URL"].strip().rstrip("/")
        asset_store = R2AssetStore(
            client=build_r2_client(), bucket=bucket, public_base_url=public_base,
            cache_control="public, max-age=31536000, immutable",
        )

    url_updates: dict[str, str] = {}
    manifest_assets = []
    for idx, out_file, size_bytes in rendered:
        object_key = slide_key(plate_id, revision, idx)
        digest = sha256_file(out_file)
        asset_url = object_key
        if asset_store is not None:
            stored = asset_store.put_file(out_file, object_key, "image/jpeg")
            asset_url = stored.url
            url_updates[f"slide_{idx}_url"] = stored.url
            print(f"[R2] sha256={stored.sha256} bytes={stored.size_bytes}")
        manifest_assets.append({
            "slide_number": idx, "object_key": object_key, "url": asset_url,
            "sha256": digest, "size_bytes": out_file.stat().st_size,
        })
        print(f"[OK] slide-{idx}.jpg -> {size_bytes / 1024:.1f} KB -> {object_key}")

    manifest = build_manifest(plate_id, revision, manifest_assets)
    manifest_path = out_dir / "manifest.json"
    write_manifest(manifest_path, manifest)
    manifest_key = f"{revision_prefix(plate_id, revision)}/manifest.json"
    if asset_store is not None:
        stored_manifest = asset_store.put_file(manifest_path, manifest_key, "application/json")
        print(f"[R2] manifest={stored_manifest.url} sha256={stored_manifest.sha256}")
        # Legacy four-column pointer is updated only after approval + asset upload.
        update_supabase_urls(plate_id, url_updates)
        print(f"[PROMOTED] Approved HER revision {revision} is now the Supabase-selected asset set.")
    else:
        print(f"[DRY-RUN] Local render only; no approval or remote writes required.")
        print(f"[DRY-RUN] manifest written locally: {manifest_path}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
