import os
import sys
import argparse
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path.cwd() / ".env", override=True)

ZERNIO_BASE = "https://zernio.com/api/v1"


def env(name):
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing environment variable: {name}")
    return value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("plate_id")
    args = parser.parse_args()

    sb_url = env("SUPABASE_URL").rstrip("/")
    sb_key = env("SUPABASE_SERVICE_ROLE_KEY")
    z_key = env("ZERNIO_API_KEY")

    sb_headers = {
        "apikey": sb_key,
        "Authorization": f"Bearer {sb_key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation"
    }

    print("\nHER PUBLISHER — RECONCILIATION")
    print("Plate:", args.plate_id)

    # Read the existing database record.
    r = httpx.get(
        f"{sb_url}/rest/v1/her_plates",
        headers=sb_headers,
        params={
            "select": (
                "id,status,publish_state,publish_attempt_id,"
                "zernio_post_id,zernio_account_id,zernio_status,"
                "ig_post_id,ig_permalink,published_at"
            ),
            "id": f"eq.{args.plate_id}"
        },
        timeout=30
    )
    r.raise_for_status()

    rows = r.json()
    if len(rows) != 1:
        raise RuntimeError(f"Expected one plate; found {len(rows)}")

    plate = rows[0]
    post_id = plate.get("zernio_post_id")

    if not post_id:
        raise RuntimeError(
            "No Zernio post ID. Cannot safely reconcile automatically."
        )

    if plate["publish_state"] not in (
        "uncertain", "in_progress", "published"
    ):
        raise RuntimeError(
            f"Unexpected publish_state: {plate['publish_state']}"
        )

    print("Database state:", plate["publish_state"])
    print("Zernio post ID:", post_id)

    # Read the existing Zernio post. This does not publish anything.
    r = httpx.get(
        f"{ZERNIO_BASE}/posts/{post_id}",
        headers={"Authorization": f"Bearer {z_key}"},
        timeout=30
    )
    r.raise_for_status()

    data = r.json()
    post = data.get("post", data)

    z_status = post.get("status", "unknown")
    platforms = post.get("platforms", [])

    instagram_targets = [
        p for p in platforms
        if p.get("platform") == "instagram"
    ]

    expected_account = plate.get("zernio_account_id")

    if expected_account:
        matching = [
            p for p in instagram_targets
            if (
                p.get("accountId") == expected_account
                or (
                    isinstance(p.get("accountId"), dict)
                    and p["accountId"].get("_id") == expected_account
                )
            )
        ]
    else:
        matching = instagram_targets

    if len(matching) != 1:
        print("Instagram targets found:", len(instagram_targets))
        raise RuntimeError(
            "Could not uniquely identify the intended Instagram target. "
            "No database changes made."
        )

    instagram = matching[0]
    ig_status = instagram.get("status", "unknown")
    ig_post_id = instagram.get("platformPostId")
    permalink = instagram.get("platformPostUrl")

    print("Zernio status:", z_status)
    print("Instagram status:", ig_status)
    print("Instagram post ID:", ig_post_id or "Not returned")
    print("Instagram permalink:", permalink or "Not returned")

    if z_status == "published" and ig_status == "published":

        if plate["publish_state"] == "published":
            print("\nALREADY RECONCILED")
            print("No database changes needed.")
            return

        payload = {
            "status": "published",
            "publish_state": "published",
            "zernio_status": "published",
            "error_log": None
        }

        if ig_post_id:
            payload["ig_post_id"] = ig_post_id

        if permalink:
            payload["ig_permalink"] = permalink

        published_at = (
            instagram.get("publishedAt")
            or post.get("publishedAt")
        )
        if published_at:
            payload["published_at"] = published_at

        # Compare-and-set: update only the state we actually read.
        patch_params = {
            "id": f"eq.{args.plate_id}",
            "publish_state": f"eq.{plate['publish_state']}",
            "zernio_post_id": f"eq.{post_id}"
        }

        attempt_id = plate.get("publish_attempt_id")
        if attempt_id:
            patch_params["publish_attempt_id"] = f"eq.{attempt_id}"

        r = httpx.patch(
            f"{sb_url}/rest/v1/her_plates",
            headers=sb_headers,
            params=patch_params,
            json=payload,
            timeout=30
        )
        r.raise_for_status()

        updated = r.json()
        if len(updated) != 1:
            raise RuntimeError(
                "No unique row updated. Inspect Supabase before proceeding."
            )

        print("\nRECONCILIATION SUCCESSFUL")
        print("Plate:", args.plate_id)
        print("Database status:", updated[0]["status"])
        print("Publish state:", updated[0]["publish_state"])
        print("Zernio status:", updated[0]["zernio_status"])
        print("Permalink:", updated[0].get("ig_permalink"))

    elif z_status in ("publishing", "scheduled") or ig_status in (
        "processing", "publishing", "scheduled", "pending"
    ):
        print("\nPUBLICATION STILL PROCESSING")
        print("No database changes made.")
        print("Do not publish again.")

    elif z_status in ("failed", "partial") or ig_status in (
        "failed", "partial"
    ):
        print("\nPUBLICATION NEEDS MANUAL REVIEW")
        print("No database changes made.")
        print("Do not automatically retry.")

    else:
        print("\nUNRECOGNIZED STATUS")
        print("No database changes made.")
        print("Manual inspection required.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("\nRECONCILIATION ERROR:", str(error))
        sys.exit(1)
