# Approval-gated visual asset promotion v1.0

## Operating sequence
1. Create/maintain canonical `content.json` in `raw_slides/{HER-ID}/`.
2. Render locally: `python scripts/prep_and_upload.py HER-08 --dry-run`.
3. Validate and approve content:
   `python scripts/her_editorial.py validate raw_slides/HER-08`
   `python scripts/her_editorial.py approve-content raw_slides/HER-08 --reviewer NAME`
4. Approve the exact rendered files:
   `python scripts/her_editorial.py approve-visual raw_slides/HER-08 --reviewer NAME --visual-dir ready_slides/HER-08`
5. Promote: `python scripts/prep_and_upload.py HER-08`.

## Gate behaviour
Live promotion requires:
- `lifecycle.json` state `visual_approved`.
- Matching content ID and revision.
- Matching SHA-256 snapshot of canonical content, source assets and every rendered JPEG.
- Exactly four slides for the current legacy Supabase publishing contract.

The uploader renders locally first, verifies the approval snapshot, then creates R2 and Supabase clients. It cannot upload or update Supabase before approval passes. A changed visual or content file blocks promotion and requires a new review. Dry-run remains local-only.

## Compatibility and limitations
The existing four Supabase slide URL columns remain unchanged. Existing previously promoted records are not retroactively audited by this gate. This is an application-level promotion gate; direct manual R2/Supabase edits can bypass it. The publisher still requires `status=ready`, so the Supabase URL pointer is the publishable selection. No production R2/Supabase/Zernio action is performed by this implementation.
