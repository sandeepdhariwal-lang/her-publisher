# Railway runtime boundary

This service is a minimal health/readiness surface for the HER Publisher Python package.
It does not expose content mutation, asset upload, approval, or social publishing endpoints.
The existing CLI remains the execution interface. Live publication remains explicitly gated
by the CLI's `--publish` flag and the existing account/reconciliation safeguards.

`/health/live` reports process liveness. `/health/ready` reports only whether required
configuration variables are present; it never returns secret values and does not perform
remote writes. Publishing is disabled in the runtime API.
