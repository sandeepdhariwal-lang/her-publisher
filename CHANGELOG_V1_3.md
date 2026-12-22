# Changelog — HER Publisher v1.3

- Wired the R2 asset adapter into `prep_and_upload.py`.
- Preserved R2 public URL shape, object key naming and immutable cache headers.
- Added SHA-256 object metadata and checksum logging.
- Wired `ZernioGateway` into the publisher for post creation and status reads.
- Preserved existing Supabase lock, account verification, post-ID persistence,
  status confirmation and reconciliation behaviour.
- Updated lifecycle tests to mock the provider-neutral gateway.
- Added integration documentation.
- No live cloud resources or social accounts were modified.
