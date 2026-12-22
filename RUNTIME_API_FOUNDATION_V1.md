# HER Runtime API Foundation v1

## Scope
This change adds the first authenticated runtime operation: side-effect-free validation of a HER content-schema v1.0 object. It reuses the canonical validator in `her_platform.editorial`.

## Endpoint
- `POST /v1/validate-content`
- Authentication: `Authorization: Bearer $HER_RUNTIME_API_TOKEN`
- Body: `{"content": { ... HER content object ... }}`
- Response: `status=valid|invalid`, content identity, slide count and validation findings.

## Safety
- Fails closed with HTTP 503 if `HER_RUNTIME_API_TOKEN` is not configured.
- Uses constant-time token comparison.
- Does not read or write Supabase, R2 or Zernio.
- Does not render, promote, approve or publish content.
- Does not expose arbitrary command execution.
- Existing publishing CLI and explicit `--publish` gate remain unchanged.

## Deliberate boundary
This is an API operation, not yet a durable asynchronous job queue. Job persistence and orchestration must be supplied by the next layer (Cloudflare Workflows / durable state) before long-running operations are exposed. This avoids pretending that in-memory or container-local state is durable.

## Local check
```bash
export HER_RUNTIME_API_TOKEN='replace-with-a-long-random-secret'
uvicorn app:app --host 127.0.0.1 --port 8080
curl -X POST http://127.0.0.1:8080/v1/validate-content \
  -H "Authorization: Bearer $HER_RUNTIME_API_TOKEN" \
  -H 'Content-Type: application/json' \
  --data-binary @request.json
```
