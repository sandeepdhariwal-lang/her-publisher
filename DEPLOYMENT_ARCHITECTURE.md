# HER deployment architecture

## Runtime boundary

- Cloudflare Worker: public health/readiness endpoint only.
- Python publisher: canonical editorial, validation, rendering, storage and publishing engine.
- GitHub: source control and CI execution environment.
- R2, Supabase and Zernio: existing HER storage, state and social publishing integrations.

The Worker does not execute Python and does not publish content. The current Worker returns health metadata only. Do not add a live publishing endpoint until authenticated job dispatch, approval verification, destination verification, idempotency and audit logging are implemented and tested.

## Safety controls

- Publishing remains disabled by default.
- Never place R2, Supabase, Zernio or GitHub credentials in source code.
- Keep HER credentials isolated from RankMyASIN.
- Do not overwrite immutable R2 assets when identity or revision is unclear.
- Live publishing requires explicit approval and verified Instagram destination.

## Current deployment

Worker name: her-publisher  
Endpoint: https://her-publisher.sandeepdhariwal.workers.dev/  
Health: /health/live and /health/ready
