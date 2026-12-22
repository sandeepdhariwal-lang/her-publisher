# HER Editorial Lifecycle v1.0

## Purpose
A local-first, explicit approval gate between research/story content and visual production/publishing. It adds no Supabase migrations and makes no cloud calls.

## Canonical package
Each editorial package is a directory containing `content.json`, referenced local assets, and an automatically written `lifecycle.json`. JSON Schema: `04_IMPLEMENTATION/schemas/her-content-v1.0.schema.json`.

Required content: identity/revision, pillar, editorial thesis, source provenance, claim ledger and ordered slides. Every claim must cite at least one known source; claims marked `needs_review` block approval. Slide claim references must resolve.

## Commands
```bash
python scripts/her_editorial.py validate path/to/package
python scripts/her_editorial.py status path/to/package
python scripts/her_editorial.py approve-content path/to/package --reviewer "Name" --note "..."
python scripts/her_render.py path/to/package --output path/to/ready_slides
python scripts/her_editorial.py approve-visual path/to/package --reviewer "Name" --note "..." --visual-dir path/to/ready_slides
python scripts/her_editorial.py verify path/to/package
python scripts/her_editorial.py reject path/to/package --reviewer "Name" --note "..."
```

## Visual production
The local renderer currently supports the four HER reference-story slide roles. It produces deterministic 1080 × 1350 progressive JPEGs and a package manifest. Its diagrams are original schematic illustrations, not documentary photographs, measured surveys or historically exact reconstructions.

- Slide 1: abstract temple/chariot composition.
- Slide 2: 24-marker wheel diagram.
- Slide 3: three-part architectural sequence.
- Slide 4: schematic lost/surviving/roofless condition key.

Use `examples/reference-story/VISUAL_BRIEF.md` for the content-specific visual brief and `VISUAL_QA_CHECKLIST_V1.md` before human visual approval. The checklist is a review aid, not an automated claim of factual accuracy. The renderer does not create archival imagery or independently verify the historical details depicted.

## State transitions
`draft -> content_approved -> visual_approved`
`draft/content_approved -> rejected`

Visual approval captures SHA-256 for canonical content and every declared slide asset. `verify` fails if content or any asset changes after approval. Editing an approved package requires a new revision/package directory; do not overwrite an approved revision.

## Safety boundaries
- Approval is explicit and reviewer-attributed; file presence is not approval.
- The tool is local-only. It does not upload, publish, write Supabase or call Zernio.
- It validates provenance links and workflow completeness, not factual truth.
- Publishing must check `visual_approved` plus a valid frozen snapshot before future orchestration integration.
- Existing four-slide Supabase publisher constraint remains unchanged.
