# Changelog

## 1.1.0 — 2026-12-22

- Added HER Content Package manifest schema v1.0 with explicit ordered slide assets.
- Added validation for content ID, revision, slide count, contiguous ordering, filenames and local asset existence.
- Added backward-compatible discovery of legacy `slide-N` files.
- Updated image preparation to use manifests where present.
- Added a fail-closed boundary: live R2/Supabase sync remains four-slide-only until the legacy Supabase schema and publisher are migrated; local dry-run preparation supports variable slide counts.
- Added five content-package tests; total suite now has 11 passing tests.
- Removed local `.env`, virtual environment, Git metadata, backup copies and unrelated Brand Carousel validation script from the clean delivery archive.
- Added repository setup documentation and dependency declarations.
