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

Apply the HER runtime migrations in timestamp order before deploying this revision, including `20261222170000_add_her_asset_approval_nonce.sql` for single-use approval replay protection. The migration creates `public.her_runtime_jobs`, enables RLS, revokes access from `anon` and `authenticated`, and grants table access only to `service_role`.

Do not commit any secret or private signing material. The Durable Object passes only the second secret into the Python container at startup. The container has outbound internet disabled.

## Deploy prerequisites
- Workers Paid / Containers entitlement enabled for the account.
- Wrangler version supporting Containers and Workflow exports.
- Docker build context resolves the repository root Dockerfile.
- All required secrets configured, including the approval public key.
- Validate the generated configuration and perform a non-production deployment before production use.

## Persistence and asset boundary
- Supabase `her_runtime_jobs` is the operational job ledger; the Cloudflare Workflow remains the execution engine.
- Job input, result, error and lifecycle timestamps are persisted. The API creates the ledger row before dispatch.
- If the R2 promotion succeeds but Workflow creation fails, the job remains queued with a diagnostic error instead of being marked terminal. An authenticated operator can call `POST /v1/jobs/{job_id}/dispatch` to recover it. Recovery reads the persisted job, verifies the immutable R2 object and SHA-256, then creates the Workflow using the original job ID. It does not require or reuse the original signed approval.
- Recovery is limited to queued jobs. If the expected R2 object is missing or its checksum metadata differs, the job is marked errored and a new signed approval request is required. Completed/running/errored jobs are not re-dispatched by this route.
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
- Approval nonces are recorded in a dedicated unique ledger column. A nonce can be accepted only once across asset jobs; a replay receives HTTP 409 before any R2 write. A new signature (new nonce) is required for a separate approval attempt.
- This operation does not update `her_plates` publishing pointers and does not publish.
- The upload request body carries base64 data; keep individual objects at or below 8 MB. For larger assets, implement multipart upload separately.


## Offline approval issuer

The repository includes `scripts/asset-approval.mjs`, a Node.js built-in-crypto CLI:
1. Generate a signing keypair in a trusted offline environment:
   `node scripts/asset-approval.mjs keygen --private-out /secure/her-approval-private.pem --public-out her-approval-public.b64`
2. Configure the printed base64 public key as Worker secret `HER_ASSET_APPROVAL_PUBLIC_KEY`. Never upload the private key to GitHub, Cloudflare, Supabase or the runtime.
3. Only after a human has independently verified that the exact revision is visually approved and its immutable object/checksum is correct, sign the exact asset fields:
   `HER_ASSET_APPROVAL_PRIVATE_KEY_PEM="$(cat /secure/her-approval-private.pem)" node scripts/asset-approval.mjs sign --content-id HER-08 --revision 0001 --object-key plates/HER-08/revisions/0001/slides/slide-001.jpg --sha256 <64-char-lowercase-hex> --content-type image/jpeg`
4. Attach the returned approval object to the matching `store_approved_asset` request. Each signature expires within 30–600 seconds and is bound to one object key, digest and content type.

This CLI is an offline signing utility, not an automated editorial approval engine. It does not read or attest to Supabase lifecycle state, validate a frozen content snapshot, or decide whether visual approval has been granted. The operator must perform those checks before invoking it. Never make the private key available to an AI agent, web endpoint or production Worker.

CI runs deterministic issuer tests and verifies Ed25519 signatures; it does not access keys, R2, Supabase or production services.


## Workflow reconciliation and audit trail

- `POST /v1/jobs/{job_id}/reconcile` inspects the Cloudflare Workflow instance using its original job ID and synchronizes the Supabase ledger with the authoritative Workflow status.
- If a queued job has no Workflow instance, reconciliation attempts dispatch with the same ID. If the create response is ambiguous, it checks the original ID before reporting failure; it never intentionally creates a second instance.
- A queued job is limited to five recorded reconciliation attempts. After that, automatic recovery stops and requires operator review.
- Running or terminal jobs whose Workflow instance cannot be found are never restarted automatically. The endpoint returns HTTP 409 with `manual_review_required: true`.
- Workflow statuses `queued`, `running`, `paused`, `waiting`, `waitingForPause`, `rollingBack`, `complete`, `errored` and `terminated` are mapped into the existing four-state Supabase job ledger. Paused/waiting/rolling-back instances remain operationally running in the ledger. An unrecognized status is recorded for manual review and never reported as successfully reconciled.
- `GET /v1/jobs/{job_id}/events` returns the append-only reconciliation history, including attempt number, ledger transition, Workflow status and diagnostic details.
- The audit table `public.her_runtime_job_events` is private to `service_role`. Apply migration `20261222180000_add_her_runtime_job_events.sql` before enabling reconciliation.
- Reconciliation is operator-triggered in this revision. No Cron Trigger or unattended retry loop is enabled.

The reconciliation endpoint requires the same `Authorization: Bearer $HER_API_TOKEN` as other job operations. This code change does not apply the migration, deploy the Worker, mutate R2, or publish content.
