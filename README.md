# HER Publisher

Independent Heritage Engineering (HER) publishing pipeline.

## Architecture

- **Cloudflare Worker**: lightweight health/readiness endpoint only.
- **Python publisher**: canonical editorial lifecycle, content validation, rendering, asset storage and guarded publishing CLI.
- **GitHub Actions**: intended CI and controlled execution environment for the Python engine.
- **R2, Supabase and Zernio**: existing HER storage, state and social publishing integrations.

Worker endpoint: https://her-publisher.sandeepdhariwal.workers.dev/

Health endpoints:
- `/health/live`
- `/health/ready`

## Safety

Instagram publishing remains disabled by default and requires explicit `--publish` after destination verification. Never place production credentials in source. HER credentials must remain isolated from RankMyASIN. Do not overwrite immutable R2 assets when identity or revision is unclear.

## Source status

The validated v3.7 Python source package is staged separately and its local test suite passes **35/35**. The repository currently contains the Worker runtime and deployment documentation; the full Python source has not yet been committed here. Python CI must be enabled only after the source and test tree are committed.
