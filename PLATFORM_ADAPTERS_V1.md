# HER Platform Adapters v1

This additive layer introduces provider-neutral contracts without changing
production scripts or cloud resources.

## Contracts
- `AssetStore.put_file(source, key, content_type) -> StoredAsset`
- `PublishingGateway.create_post(PublishRequest) -> provider response`
- `PublishingGateway.get_post(post_id) -> provider response`

`PublishRequest` carries content identity, revision, ordered media URLs,
destination platform/account pairs, and a mandatory idempotency key.

## Adapters
- `LocalFilesystemAssetStore`: offline/test adapter with immutable object keys.
- `R2AssetStore`: Cloudflare R2 via an injected boto3 S3-compatible client.
- `ZernioGateway`: provider adapter supporting multiple platform targets.

The Zernio adapter does not poll or declare publication successful. Existing
lifecycle/reconciliation logic remains authoritative for that decision.

## Safety boundaries
- Credentials are supplied by the caller, not loaded from source files.
- No network calls occur during import or test discovery.
- R2 client creation and credential handling remain the caller's responsibility.
- Zernio create requests pass through the caller's `Idempotency-Key`.
- A provider response is not proof of publication.
- `publish_her_plate.py` remains unchanged and is still the production path.

See the classes and docstrings in `her_platform/` for usage.
