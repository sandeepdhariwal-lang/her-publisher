# HER Trial Architecture v1.0

**Status:** Frozen for the trial project  
**Purpose:** Prove the editorial-to-publication workflow with the smallest dependable system.

## Product boundary

HER (Heritage Engineering) is an independent editorial content system. Its research sources, editorial rules, content schema, visual language and publishing workflow are HER-owned. Brand Carousel is a separate project and is not part of this implementation.

The trial is intended to validate content quality and a repeatable workflow. It is not being designed for enterprise compliance, commercial SLAs or high-volume multi-tenant operation.

## Frozen workflow

`Research and source material → HER content JSON → factual/editorial review → content approval → deterministic visual rendering → visual QA and approval → asset storage → Zernio publishing → publication verification`

The workflow is deliberately understandable and operable by a small team.

## Components

- **Python HER platform:** canonical content validation, editorial lifecycle, package handling, rendering and publishing scripts.
- **Supabase:** lightweight content/job state where useful. Avoid adding tables or migrations unless a real workflow requirement needs them.
- **Cloudflare R2:** store final slide assets and manifests using revision-based object keys.
- **Zernio:** social publishing adapter for approved destinations.
- **GitHub:** source control and ordinary automated tests.

The existing `her-publisher` Worker remains a lightweight health/readiness service. The separate `her-runtime` Worker/container/workflow implementation is parked and must not become a dependency for the trial.

## Keep

- Source references attached to factual claims.
- Explicit content and visual approval.
- Revision identity and immutable final asset paths.
- Deterministic slide order and rendering.
- Basic input validation and automated tests.
- Basic job status, useful error messages and bounded retry where needed.
- Publishing destination checks and post-publication verification.
- Credentials kept outside source control.

## Do not build for this trial

- Enterprise audit/event infrastructure.
- Complex reconciliation and concurrency reservation frameworks.
- Durable orchestration/container runtime unless a demonstrated limitation requires it.
- Multi-layer cryptographic approval infrastructure.
- Multi-tenant permissions, complex roles or compliance reporting.
- Automated retry loops or monitoring services without an operational need.
- Additional database migrations merely to support parked infrastructure.

Existing experimental runtime code and migrations may remain in the repository/database for now. They are not part of the active trial path; do not spend time extending them or add new production dependencies on them.

## Operating rules

1. Build and test locally first.
2. Keep the canonical content package readable and portable.
3. Never treat source ingestion as independent fact verification.
4. Do not render or publish content that has not passed its appropriate human review.
5. Do not overwrite an approved revision; create a new revision.
6. Do not interpret a provider's post-creation acknowledgement as proof that a post is live.
7. Use dry runs and test destinations before public publishing.
8. Do not deploy, alter production credentials or publish publicly without explicit approval.

## Trial acceptance

A trial is successful when one HER story can be taken through the full path:

- source evidence captured and claims linked to sources;
- content JSON validated and approved;
- slides rendered in the correct order and visually approved;
- approved assets stored and accessible;
- Zernio submits to the intended account;
- the resulting post and slide order are checked;
- failures can be understood and safely retried manually.

## Implementation order

1. Complete and test the local editorial/content package workflow.
2. Establish one canonical story package as a reference fixture.
3. Complete deterministic rendering and visual QA.
4. Verify the Zernio adapter and account mapping without public side effects.
5. Run an end-to-end dry run.
6. Request separate approval for a controlled public trial.

Architecture changes require a demonstrated blocker in the trial workflow, not speculative scale or compliance requirements.
