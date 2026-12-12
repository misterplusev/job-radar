-- Standalone, additive migration. Never apply from a scraper.
begin;
set local lock_timeout = '4s';
create table public.job_application_marks (
    user_id uuid not null default auth.uid() references auth.users(id) on delete cascade deferrable initially deferred,
    feed text not null check (feed in ('robotics', 'tech', 'sportsbook', 'teams')),
    job_url text not null check (length(job_url) between 8 and 1800 and job_url like 'https://%'),
    status text not null check (status in ('applied','interviewing','offer','rejected','archived')),
    applied_at timestamptz not null default now(),
    primary key (user_id, feed, job_url)
);
alter table public.job_application_marks enable row level security;
revoke all on public.job_application_marks from public, anon, authenticated;
grant select, insert, delete, update(status) on public.job_application_marks to authenticated;
create policy marks_owner on public.job_application_marks for all to authenticated
    using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- No actual user data. Deferred membership checks allow a rolled-back two-owner proof.
do $$
begin
    if has_table_privilege('anon','public.job_application_marks','select') or
       has_table_privilege('anon','public.job_application_marks','insert') or
       has_table_privilege('anon','public.job_application_marks','update') or
       has_table_privilege('anon','public.job_application_marks','delete') then
        raise exception 'Unexpected anonymous access';
    end if;
end $$;
savepoint synthetic_marks;
set local role authenticated;
set local "request.jwt.claim.sub" = '00000000-0000-4000-8000-000000000001';
do $$
declare
    scope text;
begin
    foreach scope in array array['robotics','tech','sportsbook','teams'] loop
        insert into public.job_application_marks(feed,job_url,status)
        values(scope,'https://example.invalid/test','applied');
    end loop;
    update public.job_application_marks set status='interviewing' where feed='tech';
    if (select count(*) from public.job_application_marks)<>4 or
       (select count(*) from public.job_application_marks where status='interviewing')<>1 then
        raise exception 'Missing owner records';
    end if;
end $$;
set local "request.jwt.claim.sub" = '00000000-0000-4000-8000-000000000002';
do $$
begin
    if exists (select from public.job_application_marks) then raise exception 'Owner read crossed accounts'; end if;
    update public.job_application_marks set status='archived';
    if found then raise exception 'Owner update crossed accounts'; end if;
    delete from public.job_application_marks;
    if found then raise exception 'Owner deletion crossed accounts'; end if;
    begin
        insert into public.job_application_marks(user_id,feed,job_url,status)
        values('00000000-0000-4000-8000-000000000001','tech','https://example.invalid/forged','applied');
        raise exception 'Accepted invalid owner';
    exception when insufficient_privilege then null;
    end;
end $$;
rollback to synthetic_marks;
notify pgrst, 'reload schema';
commit;
