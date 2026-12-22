# HER Runtime Orchestrator v1

This is a separate Cloudflare Worker named `her-runtime`. It does not modify the existing `her-publisher` health Worker.

## Current operation
- `POST /v1/jobs` accepts only `operation: "validate_content"`.
- Cloudflare Workflows provides durable execution and retry of that operation.
- A Durable Object supervises the Python 3.11 container and passes the runtime API token at container start.
- `GET /v1/jobs/{job_id}` returns the durable Supabase job record (not a short-lived in-memory status).
- Both API routes require `Authorization: Bearer $HER_API_TOKEN`.

## Secrets required before deployment
Set these Worker secrets with Wrangler:
- `HER_API_TOKEN`: caller-to-orchestrator bearer token.
- `HER_RUNTIME_API_TOKEN`: orchestrator-to-Python bearer token.
- `SUPABASE_URL`: HER Supabase project URL.
- `SUPABASE_SERVICE_ROLE_KEY`: server-only key used by the Worker to write/read the private job ledger. Never pass it into the Python container or expose it to clients.

Apply `supabase/migrations/20261222120000_create_her_runtime_jobs.sql` before deploying this revision. The migration creates `public.her_runtime_jobs`, enables RLS, revokes access from `anon` and `authenticated`, and grants table access only to `service_role`.

Do not commit either value. The Durable Object passes only the second secret into the Python container at startup. The container has outbound internet disabled.

## Deploy prerequisites
- Workers Paid / Containers entitlement enabled for the account.
- Wrangler version supporting Containers and Workflow exports.
- Docker build context resolves the repository root Dockerfile.
- Both secrets configured.
- Validate the generated configuration and perform a non-production deployment before production use.

## Persistence and asset boundary
- Supabase `her_runtime_jobs` is the operational job ledger; the Cloudflare Workflow remains the execution engine.
- Job input, result, error and lifecycle timestamps are persisted. The API creates the ledger row before dispatch and records dispatch failures.
- The existing Python `R2AssetStore` remains the canonical immutable asset adapter for HER's `her-plates` bucket. The current `validate_content` operation does not upload assets and does not receive R2 credentials. A future render/promote operation must use that adapter behind the visual-approval gate.
- No production schema migration, R2 write, or deployment is performed by the code change itself.

## Explicit scope boundary
The first workflow executes content validation only. Rendering, editorial approvals, R2 promotion, Supabase state transitions and Zernio publishing are not exposed as jobs yet. Add each operation only after its exact input/output contract, persistence and approval gate are tested. Publishing must remain a separate approval-gated operation.

## Local development
Install dependencies, then run `npm run dev` from this directory. Configure local secrets in `.dev.vars` (never commit it).
