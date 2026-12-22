-- HER durable runtime job ledger.
-- Private to the orchestrator: no anon/authenticated Data API access.
create table if not exists public.her_runtime_jobs (
  id text primary key,
  operation text not null check (operation in ('validate_content')),
  status text not null check (status in ('queued', 'running', 'complete', 'errored')),
  input jsonb not null,
  result jsonb,
  error text,
  created_at timestamptz not null default now(),
  started_at timestamptz,
  completed_at timestamptz,
  updated_at timestamptz not null default now()
);

create index if not exists her_runtime_jobs_status_created_idx
  on public.her_runtime_jobs (status, created_at desc);

alter table public.her_runtime_jobs enable row level security;

revoke all on table public.her_runtime_jobs from anon, authenticated;
grant all on table public.her_runtime_jobs to service_role;

comment on table public.her_runtime_jobs is
  'Private durable execution ledger for HER Cloudflare Workflows. Access is restricted to service_role; workflow payloads and results are retained here for operational traceability.';
