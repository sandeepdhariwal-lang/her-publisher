-- Enforce single-use Ed25519 approval nonces across HER asset jobs.
-- Existing jobs remain valid with NULL approval_nonce.
alter table public.her_runtime_jobs
  add column if not exists approval_nonce text;

create unique index if not exists her_runtime_jobs_approval_nonce_uidx
  on public.her_runtime_jobs (approval_nonce)
  where approval_nonce is not null;

comment on column public.her_runtime_jobs.approval_nonce is
  'Single-use nonce from a signed HER asset approval; unique when present to prevent approval replay.';
