import os
import sys
import json
import uuid
import argparse
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from her_platform.contracts import PublishRequest, PublishTarget
from her_platform.publishing import ZernioGateway

load_dotenv(Path.cwd() / ".env", override=True)

ZERNIO_BASE = "https://zernio.com/api/v1"
EXPECTED_USERNAME = "yantra.codex"


def env(name):
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing environment variable: {name}")
    return value


def supabase_request(method, plate_id, key, base_url, params=None, body=None):
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation"
    }
    return httpx.request(
        method,
        f"{base_url}/rest/v1/her_plates",
        headers=headers,
        params={"id": f"eq.{plate_id}", **(params or {})},
        json=body,
        timeout=30
    )


def get_plate(plate_id, key, base_url):
    response = supabase_request(
        "GET", plate_id, key, base_url,
        params={
            "select": "id,slug,title,caption,status,publish_state,"
                      "publish_attempt_id,slide_1_url,slide_2_url,"
                      "slide_3_url,slide_4_url,zernio_post_id"
        }
    )
    response.raise_for_status()
    rows = response.json()
    if len(rows) != 1:
        raise RuntimeError(f"Expected one plate; found {len(rows)}")
    return rows[0]


def verify_account(api_key, account_id):
    response = httpx.get(
        f"{ZERNIO_BASE}/accounts",
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=30
    )
    response.raise_for_status()

    accounts = response.json().get("accounts", [])
    account = next(
        (a for a in accounts if a.get("_id") == account_id),
        None
    )

    if not account:
        raise RuntimeError("Configured Zernio account not found")

    if account.get("platform") != "instagram":
        raise RuntimeError("Destination is not an Instagram account")

    if account.get("username", "").lower() != EXPECTED_USERNAME:
        raise RuntimeError("Destination is not @yantra.codex")

    if account.get("isActive") is not True:
        raise RuntimeError("Instagram account is inactive")


def verify_images(urls):
    if len(urls) != 4 or not all(urls):
        raise RuntimeError("Exactly four image URLs are required")

    for i, url in enumerate(urls, 1):
        if not url.startswith("https://"):
            raise RuntimeError(f"Slide {i}: HTTPS required")

        with httpx.stream(
            "GET", url,
            headers={"Range": "bytes=0-0"},
            follow_redirects=True,
            timeout=30
        ) as response:
            if response.status_code not in (200, 206):
                raise RuntimeError(
                    f"Slide {i}: HTTP {response.status_code}"
                )
            if "image/" not in response.headers.get(
                "content-type", ""
            ).lower():
                raise RuntimeError(f"Slide {i}: Invalid image content type")


def update_attempt(plate_id, attempt_id, key, base_url, body):
    response = supabase_request(
        "PATCH", plate_id, key, base_url,
        params={
            "publish_state": "eq.in_progress",
            "publish_attempt_id": f"eq.{attempt_id}"
        },
        body=body
    )
    response.raise_for_status()
    rows = response.json()
    if len(rows) != 1:
        raise RuntimeError("Could not confirm publishing-state update")
    return rows[0]




def wait_for_zernio_publication(api_key, post_id, timeout_seconds=300,
                                interval_seconds=10, account_id=None,
                                gateway=None):
    """Poll one existing post and verify the intended Instagram account."""
    if not account_id:
        raise RuntimeError("Expected Zernio account ID is required")

    deadline = time.monotonic() + timeout_seconds

    while True:
        if gateway is not None:
            data = gateway.get_post(post_id)
        else:
            response = httpx.get(
                f"{ZERNIO_BASE}/posts/{post_id}",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=30
            )
            response.raise_for_status()
            data = response.json()
        if not isinstance(data, dict):
            raise RuntimeError("Invalid Zernio post response")

        post = data.get("post", data)
        if not isinstance(post, dict):
            raise RuntimeError("Invalid Zernio post object")

        returned_post_id = post.get("_id") or post.get("id")
        if returned_post_id != post_id:
            print("Publication check: Zernio post ID mismatch")
            return post, {}, "manual_review"

        platforms = post.get("platforms")
        if not isinstance(platforms, list):
            print("Publication check: malformed Instagram platforms")
            return post, {}, "manual_review"

        instagram_entries = [
            p for p in platforms
            if isinstance(p, dict) and p.get("platform") == "instagram"
        ]

        matching = [
            p for p in instagram_entries
            if p.get("accountId") == account_id
        ]

        # Fail closed: never accept a result for another or unknown account.
        if len(matching) != 1:
            print("Publication check: Instagram account identity unverified")
            return post, {}, "manual_review"

        instagram = matching[0]
        z_status = post.get("status", "unknown")
        ig_status = instagram.get("status", "unknown")

        print(
            f"Publication check: Zernio={z_status}, "
            f"Instagram={ig_status}, account=verified"
        )

        if z_status == "published" and ig_status == "published":
            return post, instagram, "published"

        if z_status in ("failed", "partial") or ig_status in (
            "failed", "partial"
        ):
            return post, instagram, "manual_review"

        if time.monotonic() >= deadline:
            return post, instagram, "timeout"

        time.sleep(min(interval_seconds, max(0, deadline - time.monotonic())))




def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("plate_id", nargs="?", default="HER-08")
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Explicitly authorize a live Instagram publishing request"
    )
    args = parser.parse_args()

    plate_id = args.plate_id
    publish = args.publish

    sb_url = env("SUPABASE_URL").rstrip("/")
    sb_key = env("SUPABASE_SERVICE_ROLE_KEY")
    z_key = env("ZERNIO_API_KEY")
    account_id = env("ZERNIO_ACCOUNT_ID")

    print("\nHER PUBLISHER")
    print("Mode:", "LIVE PUBLISH" if publish else "DRY RUN")
    print("Plate:", plate_id)
    print("Destination: @yantra.codex")

    plate = get_plate(plate_id, sb_key, sb_url)

    if plate.get("status") != "ready":
        raise RuntimeError("Plate must have status=ready")

    if plate.get("publish_state") != "idle":
        raise RuntimeError(
            f"Publish state is {plate.get('publish_state')}; "
            "manual reconciliation may be required"
        )

    if plate.get("zernio_post_id"):
        raise RuntimeError(
            "A Zernio post ID already exists. Reconcile before retrying."
        )

    caption = (plate.get("caption") or "").strip()
    if not caption:
        raise RuntimeError("Caption is empty")

    urls = [plate.get(f"slide_{i}_url") for i in range(1, 5)]

    verify_account(z_key, account_id)
    verify_images(urls)

    print("Supabase record: PASS")
    print("Editorial status: ready")
    print("Publishing state: idle")
    print("Zernio account: PASS")
    print("Four public images: PASS")
    print("Caption: PASS")

    if not publish:
        print("\nDRY RUN PASSED")
        print("No database changes made.")
        print("No Zernio post created.")
        print("Nothing published.")
        return

    # Atomically claim this plate before making the external write.
    attempt_id = str(uuid.uuid4())

    lock = supabase_request(
        "PATCH", plate_id, sb_key, sb_url,
        params={
            "status": "eq.ready",
            "publish_state": "eq.idle",
            "publish_attempt_id": "is.null",
            "zernio_post_id": "is.null"
        },
        body={
            "publish_state": "in_progress",
            "publish_attempt_id": attempt_id,
            "publish_started_at": datetime.now(
                timezone.utc
            ).isoformat()
        }
    )
    lock.raise_for_status()

    if len(lock.json()) != 1:
        raise RuntimeError(
            "Publishing lock not acquired. Another process may own it."
        )

    print("\nPublishing lock acquired.")
    print("Sending one idempotent request to Zernio...")

    zernio_post_id = None
    gateway = ZernioGateway(api_key=z_key, timeout=90)

    try:
        publish_request = PublishRequest(
            content_id=plate_id,
            revision=1,
            caption=caption,
            media_urls=urls,
            targets=[PublishTarget("instagram", account_id)],
            idempotency_key=attempt_id,
            publish_now=True,
        )
        data = gateway.create_post(publish_request)
        post = data.get("post", {})
        zernio_post_id = post.get("_id") or post.get("id")

        if not zernio_post_id:
            raise RuntimeError(
                "Zernio accepted the request but returned no post ID. "
                "Publishing lock retained for manual reconciliation."
            )

        # Persist the post ID immediately, before waiting for publication.
        update_attempt(
            plate_id, attempt_id, sb_key, sb_url,
            {
                "zernio_post_id": zernio_post_id,
                "zernio_account_id": account_id,
                "zernio_status": post.get("status", "unknown")
            }
        )

        print("Zernio post ID saved:", zernio_post_id)
        print("Checking publication status for up to five minutes...")

        final_post, instagram, outcome = wait_for_zernio_publication(
            z_key, zernio_post_id,
            timeout_seconds=300,
            interval_seconds=10,
            account_id=account_id,
            gateway=gateway
        )

        zernio_status = final_post.get("status", "unknown")
        platform_status = instagram.get("status", "unknown")
        permalink = instagram.get("platformPostUrl")

        if outcome == "published":
            update_attempt(
                plate_id, attempt_id, sb_key, sb_url,
                {
                    "publish_state": "published",
                    "status": "published",
                    "published_at": (
                        final_post.get("publishedAt")
                        or datetime.now(timezone.utc).isoformat()
                    ),
                    "zernio_post_id": zernio_post_id,
                    "zernio_account_id": account_id,
                    "zernio_status": "published",
                    "ig_post_id": instagram.get("platformPostId"),
                    "ig_permalink": permalink,
                    "error_log": None
                }
            )

            print("\nPUBLICATION CONFIRMED")
            print("Plate:", plate_id)
            print("Zernio post ID:", zernio_post_id)
            print("Instagram post ID:",
                  instagram.get("platformPostId") or "Not returned")
            print("Instagram permalink:", permalink or "Not returned")
            print("Database status: published")

        else:
            update_attempt(
                plate_id, attempt_id, sb_key, sb_url,
                {
                    "publish_state": "uncertain",
                    "zernio_post_id": zernio_post_id,
                    "zernio_account_id": account_id,
                    "zernio_status": zernio_status,
                    "ig_post_id": instagram.get("platformPostId"),
                    "ig_permalink": permalink,
                    "error_log": json.dumps({
                        "message": (
                            "Publication timed out; manual review required"
                            if outcome == "timeout"
                            else "Publication requires manual review"
                        ),
                        "zernio_status": zernio_status,
                        "instagram_status": platform_status
                    })
                }
            )

            print("\nRECONCILIATION REQUIRED")
            print("Zernio status:", zernio_status)
            print("Instagram status:", platform_status)
            print("Post ID retained:", zernio_post_id)
            print("Automatic retry is blocked.")

    except Exception as error:
        # Never release the publishing lock after an uncertain external write.
        try:
            update_attempt(
                plate_id, attempt_id, sb_key, sb_url,
                {
                    "publish_state": "uncertain",
                    "zernio_post_id": zernio_post_id,
                    "zernio_account_id": account_id,
                    "error_log": json.dumps({
                        "message": str(error)[:2500],
                        "attempt_id": attempt_id,
                        "idempotency_key": attempt_id,
                        "reconciliation_required": True
                    })
                }
            )
        except Exception:
            print("CRITICAL: Could not update uncertain state.")
            print("Inspect Supabase before any retry.")

        print("\nPUBLISH OUTCOME UNCERTAIN")
        print(str(error))
        print("Do not run another publish attempt until reconciled.")
        raise SystemExit(2)
    finally:
        gateway.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("\nVALIDATION ERROR:", str(error))
        sys.exit(1)
