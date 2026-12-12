-- Manual apply only. No insert, closure, date change, alert or history rewrite.
begin;
set local lock_timeout = '3s';
create or replace function public.fill_robotics_job_text(p_rows jsonb)
returns integer language plpgsql security invoker set search_path = pg_catalog as $$
declare affected integer;
begin
    if jsonb_typeof(p_rows) is distinct from 'array' or jsonb_array_length(p_rows) > 75
       or octet_length(p_rows::text) > 1500000 then
       raise exception 'Invalid batch size';
    end if;
    if (select count(distinct x.id) from jsonb_to_recordset(p_rows) as x(id bigint)) <> jsonb_array_length(p_rows)
       then raise exception 'Repeated or missing row ID'; end if;
    update public.robotics_jobs j
       set description = d.body,
           source_payload = jsonb_set(j.source_payload, '{content_hash_v2}', to_jsonb(d.fingerprint), true)
      from jsonb_to_recordset(p_rows) as d(id bigint, url text, employer text, ats text, slug text, title text, old_hash text, fingerprint text, body text)
     where j.id=d.id and j.url=d.url and j.company=d.employer and j.title=d.title
       and j.is_active and nullif(btrim(j.description),'') is null
       and j.ats=d.ats and j.source_payload->>'provider_slug'=d.slug
       and (j.source_payload->>'content_hash_v2') is not distinct from d.old_hash
       and d.fingerprint ~ '^[a-f0-9]{32}$' and char_length(btrim(d.body)) between 80 and 100000;
    get diagnostics affected = row_count;
    return affected;
end $$;
revoke all on function public.fill_robotics_job_text(jsonb) from public, anon, authenticated;
grant execute on function public.fill_robotics_job_text(jsonb) to service_role;
do $$ begin
    if has_function_privilege('anon','public.fill_robotics_job_text(jsonb)','execute')
       or has_function_privilege('authenticated','public.fill_robotics_job_text(jsonb)','execute')
       or not has_function_privilege('service_role','public.fill_robotics_job_text(jsonb)','execute')
       or public.fill_robotics_job_text('[]'::jsonb) <> 0
       then raise exception 'Unexpected detail repair authority'; end if;
end $$;
notify pgrst, 'reload schema';
commit;
