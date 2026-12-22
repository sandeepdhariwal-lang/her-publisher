-- Durable audit history for HER job reconciliation and bounded recovery.
create table if not exists public.her_runtime_job_events (
  id bigint generated always as identity primary key,
  job_id text not null references public.her_runtime_jobs(id) on delete restrict,
  event_type text not null check (event_type in (
    'reconcile_started',
    'reconcile_limit_reached',
    'reconciled',
    'dispatch_failed',
    'asset_recovery_rejected',
    'workflow_missing_manual_review'
  )),
  from_status text,
  to_status text,
  workflow_status text,
  attempt integer not null check (attempt >= 1),
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists her_runtime_job_events_job_id_id_idx
  on public.her_runtime_job_events (job_id, id);

create index if not exists her_runtime_job_events_reconcile_attempts_idx
  on public.her_runtime_job_events (job_id, event_type)
  where event_type = 'reconcile_started';

-- Serialize attempt numbers per job so concurrent operator requests cannot
-- bypass the five-attempt ceiling.
create unique index if not exists her_runtime_job_events_attempt_uidx
  on public.her_runtime_job_events (job_id, attempt)
  where event_type = 'reconcile_started';

alter table public.her_runtime_job_events enable row level security;
revoke all on table public.her_runtime_job_events from anon, authenticated, service_role;
grant select, insert on table public.her_runtime_job_events to service_role;
grant usage, select on sequence public.her_runtime_job_events_id_seq to service_role;
revoke all on sequence public.her_runtime_job_events_id_seq from anon, authenticated;

comment on table public.her_runtime_job_events is
  'Append-only operational audit trail for HER runtime job reconciliation and recovery attempts. Access is restricted to service_role.';
