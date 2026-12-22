-- Extend the durable job ledger for approval-gated R2 asset promotion.
alter table public.her_runtime_jobs
  drop constraint if exists her_runtime_jobs_operation_check;

alter table public.her_runtime_jobs
  add constraint her_runtime_jobs_operation_check
  check (operation in ('validate_content', 'store_approved_asset'));
