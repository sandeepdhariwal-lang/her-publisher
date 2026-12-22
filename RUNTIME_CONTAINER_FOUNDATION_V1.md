# HER Runtime Container Foundation v1

Status: implementation foundation; not deployed.

## Scope

This change packages the existing HER FastAPI health/readiness application in a non-root Python 3.11 container. It does not add publishing, content mutation, orchestration, or public job APIs.

## Runtime

- Entrypoint: `uvicorn app:app`
- Bind: `0.0.0.0:8080`
- Liveness: `GET /health/live`
- Readiness: `GET /health/ready`
- Image build: repository-root `Dockerfile`

## Security

- Runs as an unprivileged `her` user.
- Environment secrets are injected by the deployment platform; none are baked into the image.
- `.env` files are excluded from the build context.
- No publishing endpoint is exposed.

## Important readiness limitation

The existing `/health/ready` endpoint checks only whether required environment variables are present. It does not verify Supabase or R2 connectivity. Do not interpret a `ready` response as proof that external services are reachable.

## Validation

Build locally:

```sh
docker build -t her-runtime:local .
```

Run locally with non-production test values:

```sh
docker run --rm -p 8080:8080 her-runtime:local
```

Check:

```sh
curl -fsS http://127.0.0.1:8080/health/live
curl -fsS http://127.0.0.1:8080/health/ready
```

## Deployment boundary

This image is a foundation for a separately named HER runtime. It must not replace or modify the existing `her-publisher` health-only Worker. Cloudflare Container deployment, secrets, Durable Object bindings, Workflows, and production resource creation are intentionally out of scope for this commit.
