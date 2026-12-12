-- Preserve all historical timestamps as unknown. Only new intents get a clock.
begin;
set local lock_timeout = '3s';
alter table public.team_job_notifications add column if not exists pending_since timestamptz;
alter table public.team_job_notifications alter column pending_since set default now();
notify pgrst, 'reload schema';
commit;
