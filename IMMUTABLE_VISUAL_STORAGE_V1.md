# HER immutable visual storage v1.0

R2 key layout in the existing `her-plates` bucket:

```text
plates/{HER-ID}/revisions/{revision:04d}/
  manifest.json
  slides/slide-001.jpg
  slides/slide-002.jpg
  ...
```

`prep_and_upload.py HER-08` reads `revision` from `raw_slides/HER-08/package.json` (default 1); `--revision N` overrides it. The manifest records ordered slide numbers, object keys, public URLs, SHA-256 and byte sizes. R2 uses immutable cache-control. Existing objects with matching SHA-256 metadata are reused; different bytes at an existing key are rejected. The current four Supabase URL columns remain the compatibility pointer and are updated only after assets and manifest upload. No database migration is required. This implementation was unit-tested; no live R2/Supabase writes or bucket-policy changes were made. The no-overwrite check is application-level; enforce write-once permissions at bucket/API level for stronger protection.
