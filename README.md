# HER Publisher

Independent Heritage Engineering (HER) publishing pipeline.

## Architecture

- **Cloudflare Worker**: lightweight health/readiness endpoint only.
- **Python platform**: canonical editorial lifecycle, content validation, rendering, asset storage and guarded publishing CLI.
- **FastAPI runtime**: minimal health/readiness API; it does not expose publishing or mutation endpoints.
- **GitHub Actions**: Python test automation and separate Cloudflare Worker deployment workflow.
- **R2, Supabase and Zernio**: HER storage, state and social publishing integrations.

Worker endpoint: https://her-publisher.sandeepdhariwal.workers.dev/

Worker health endpoints:
- `/`
- `/health/live`
- `/health/ready`

Python API health endpoints:
- `/health/live`
- `/health/ready`


## Trial architecture

HER follows the lean trial architecture in [HER_TRIAL_ARCHITECTURE_V1.md](HER_TRIAL_ARCHITECTURE_V1.md). The active path is the local-first Python platform, Supabase/R2 where needed, and Zernio for approved publishing. The separate `her-runtime` Worker/container/Workflow implementation is parked and is not required for the trial. Do not extend its audit, reconciliation or approval-signature infrastructure unless a demonstrated trial requirement makes it necessary.

## Safety

Instagram publishing remains disabled by default and requires explicit `--publish` after destination verification. Never place production credentials in source. HER credentials must remain isolated from RankMyASIN. Do not overwrite immutable R2 assets when identity or revision is unclear.

## Source and test status

The HER Publisher v3.7 Python platform and test suite are committed to this repository. The local v3.7 suite passed **35/35 tests** before integration. GitHub Actions runs the Python test suite on relevant pushes to `main` and on pull requests.

The Cloudflare Worker remains a separate health/readiness deployment. It does not execute the Python publisher or publish Instagram content. A successful Python CI run does not mean the Python runtime has been deployed.

## Configuration

Use `.env.example` as the variable-name reference. Keep actual credentials in local environment configuration or approved secret storage; never commit `.env`.

The readiness API checks for `R2_BUCKET_NAME`, matching the example environment file.
