import argparse
import os
import sys
import httpx
from dotenv import load_dotenv


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("plate_id", help="e.g. HER-07")
    args = parser.parse_args()
    plate_id = args.plate_id.strip().upper()

    sb_url = os.environ["SUPABASE_URL"].strip().rstrip("/")
    sb_key = os.environ["SUPABASE_SERVICE_ROLE_KEY"].strip()
    headers = {
        "apikey": sb_key,
        **({} if sb_key.startswith("sb_secret_") else {"Authorization": f"Bearer {sb_key}"}),
    }

    with httpx.Client(timeout=20.0) as client:
        r = client.get(f"{sb_url}/rest/v1/her_plates?id=eq.{plate_id}", headers=headers)
        r.raise_for_status()
        rows = r.json()
        if not rows:
            raise SystemExit(f"[FAIL] No Supabase row for {plate_id}")
        row = rows[0]

        print(f"[PLATE] {plate_id} | status={row.get('status')} | title={row.get('title')}")
        for idx in range(1, 5):
            url = row.get(f"slide_{idx}_url")
            if not url:
                print(f"[FAIL] slide_{idx}_url is empty")
                sys.exit(1)
            if f"/slide-{idx}.jpg" not in url:
                print(f"[WARN] Unexpected filename order in slide_{idx}_url: {url}")
            hr = client.head(url)
            ctype = hr.headers.get("content-type", "")
            clen = int(hr.headers.get("content-length", "0"))
            ok = hr.status_code == 200 and "image/jpeg" in ctype and 0 < clen < 8 * 1024 * 1024
            tag = "OK" if ok else "FAIL"
            print(f"[{tag}] slide-{idx}: HTTP {hr.status_code} | {ctype} | {clen / 1024:.1f} KB | {url}")
            if not ok:
                sys.exit(1)

    print(f"[READY] {plate_id} passed preflight. Safe to dry-run publish_her_plate.py.")


if __name__ == "__main__":
    main()
