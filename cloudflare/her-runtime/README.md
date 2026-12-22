# HER Runtime Orchestrator v1

This is a separate Cloudflare Worker named `her-runtime`. It does not modify the existing `her-publisher` health Worker.

## Current operation
- `POST /v1/jobs` accepts `validate_content` and `store_approved_asset`.
- Cloudflare Workflows provides durable execution and retry; asset promotion writes to R2 in the request handler, then the Workflow verifies the stored object and records the result.
- A Durable Object supervises the Python 3.11 container and passes the runtime API token at container start.
- `GET /v1/jobs/{job_id}` returns the durable Supabase job record (not a short-lived in-memory status).
- Both API routes require `Authorization: Bearer $HER_API_TOKEN`.

## Secrets required before deployment
Set these Worker secrets with Wrangler:
- `HER_API_TOKEN`: caller-to-orchestrator bearer token.
- `HER_RUNTIME_API_TOKEN`: orchestrator-to-Python bearer token.
- `HER_ASSET_APPROVAL_PUBLIC_KEY`: base64-encoded raw 32-byte Ed25519 public key used to verify per-asset approval signatures. Keep the corresponding private key offline in the trusted approval process.
- `SUPABASE_URL`: HER Supabase project URL.
- `SUPABASE_SERVICE_ROLE_KEY`: server-only key used by the Worker to write/read the private job ledger. Never pass it into the Python container or expose it to clients.

Apply `supabase/migrations/20261222120000_create_her_runtime_jobs.sql` before deploying this revision. The migration creates `public.her_runtime_jobs`, enables RLS, revokes access from `anon` and `authenticated`, and grants table access only to `service_role`.

Do not commit any secret or private signing material. The Durable Object passes only the second secret into the Python container at startup. The container has outbound internet disabled.

## Deploy prerequisites
- Workers Paid / Containers entitlement enabled for the account.
- Wrangler version supporting Containers and Workflow exports.
- Docker build context resolves the repository root Dockerfile.
- All required secrets configured, including the approval public key.
- Validate the generated configuration and perform a non-production deployment before production use.

## Persistence and asset boundary
- Supabase `her_runtime_jobs` is the operational job ledger; the Cloudflare Workflow remains the execution engine.
- Job input, result, error and lifecycle timestamps are persisted. The API creates the ledger row before dispatch and records dispatch failures.
- The existing Python `R2AssetStore` remains the canonical immutable asset adapter for HER's `her-plates` bucket. The current `validate_content` operation does not upload assets and does not receive R2 credentials. A future render/promote operation must use that adapter behind the visual-approval gate.
- No production schema migration, R2 write, or deployment is performed by the code change itself.

## Explicit scope boundary
The runtime exposes content validation and signature-authorized R2 asset promotion. R2 promotion requires a per-asset Ed25519 signature verified against the configured public key; the private signing key remains outside the Worker. Rendering, editorial approval decisions, Supabase publishing-pointer updates and Zernio publishing remain outside this runtime. Publishing must remain a separate approval-gated operation.

## Local development
Install dependencies, then run `npm run dev` from this directory. Configure local secrets in `.dev.vars` (never commit it).


## Approval-gated immutable R2 asset promotion
- Worker binding `HER_ASSETS` points to the existing `her-plates` bucket.
- `POST /v1/jobs` supports `store_approved_asset` only when the request includes a valid Ed25519 approval signature scoped to the exact content ID, revision, object key, SHA-256, content type, expiry and nonce.
- The request accepts one JPEG or JSON manifest (maximum 8 MB decoded object; request envelope maximum 12 MB), a revision-scoped HER object key, and a SHA-256 digest. Content type must match the key suffix. The Worker recomputes the digest before writing.
- R2 writes use an atomic create-only condition. Existing keys are accepted only when their stored SHA-256 metadata matches; different content is rejected.
- The Worker writes the R2 object before dispatching the Workflow. The Workflow then verifies the object and records its key, checksum, size and ETag in the durable job result. If dispatch fails after the write, the job is marked errored but the immutable R2 object remains; retrying the same key and same checksum is idempotent. A different checksum is rejected.
- Configure `HER_ASSET_APPROVAL_PUBLIC_KEY` as a Worker secret before enabling the operation. The private signing key must remain in the trusted approval process and must never be exposed to content-generation clients.
- The job ledger retains the signed approval evidence; newly created R2 objects retain the approval nonce and expiry as metadata.
- This operation does not update `her_plates` publishing pointers and does not publish.
- The upload request body carries base64 data; keep individual objects at or below 8 MB. For larger assets, implement multipart upload separately.
