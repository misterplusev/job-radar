-- Preserve legacy history and private marks. No public client should read legacy application flags.
SET LOCAL lock_timeout='4s';
SET LOCAL statement_timeout='20s';
REVOKE ALL PRIVILEGES ON TABLE public.applications,public.tech_applications,public.team_applications,public.robotics_applications,
public.jobs_with_applied,public.team_jobs_with_applied,public.tech_jobs_with_applied,public.robotics_jobs_with_applied
FROM PUBLIC,anon,authenticated;
REVOKE ALL PRIVILEGES ON TABLE public.job_application_marks FROM PUBLIC,anon;
ALTER VIEW public.jobs_with_applied SET (security_invoker=true);
ALTER VIEW public.robotics_jobs_with_applied SET (security_invoker=true);
ALTER VIEW public.team_jobs_with_applied SET (security_invoker=true);
ALTER VIEW public.tech_jobs_with_applied SET (security_invoker=true);
DROP POLICY IF EXISTS "anon read applications" ON public.applications;
DROP POLICY IF EXISTS applications_auth_read ON public.applications;
DROP POLICY IF EXISTS applications_auth_write ON public.applications;
DROP POLICY IF EXISTS "anon read robotics_applications" ON public.robotics_applications;
DROP POLICY IF EXISTS "anon read tech_applications" ON public.tech_applications;
DO $checks$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['applications','robotics_applications','team_applications','tech_applications',
   'jobs_with_applied','robotics_jobs_with_applied','team_jobs_with_applied','tech_jobs_with_applied'] LOOP
   IF has_table_privilege('anon','public.'||t,'SELECT,INSERT,UPDATE,DELETE') OR
     has_table_privilege('authenticated','public.'||t,'SELECT,INSERT,UPDATE,DELETE') OR
     NOT has_table_privilege('service_role','public.'||t,'SELECT')
    THEN RAISE EXCEPTION 'legacy access gate %', t; END IF;
  END LOOP;
  IF has_table_privilege('anon','public.job_application_marks','SELECT') OR
   NOT has_table_privilege('authenticated','public.job_application_marks','SELECT')
   OR NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='job_application_marks' AND policyname='marks_owner')
   THEN RAISE EXCEPTION 'private marks gate'; END IF;
  FOREACH t IN ARRAY ARRAY['jobs','robotics_jobs','tech_jobs','team_jobs'] LOOP
   IF NOT has_table_privilege('anon','public.'||t,'SELECT') THEN RAISE EXCEPTION 'board access gate %',t; END IF;
  END LOOP;
END $checks$;