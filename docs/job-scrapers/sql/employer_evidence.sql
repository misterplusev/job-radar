SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '25s';
ALTER TABLE public.team_job_scrape_runs ADD COLUMN IF NOT EXISTS observed_at timestamptz;
ALTER TABLE public.team_jobs ADD COLUMN IF NOT EXISTS date_basis text;
CREATE TABLE IF NOT EXISTS public.job_employer_evidence (
  feed text NOT NULL CHECK(feed in ('robotics','teams','tech','sportsbook')),
  run_id text NOT NULL, source text NOT NULL,
  recorded_at timestamptz NOT NULL DEFAULT now(), observed_at timestamptz,
  collection text NOT NULL CHECK (collection IN ('success','empty','empty_unverified','error','blocked','timeout','unknown')),
  returned integer NOT NULL CHECK(returned>=0), employer_verified boolean NOT NULL,
  closure_authority boolean NOT NULL, changed boolean NOT NULL, evidence jsonb NOT NULL,
  PRIMARY KEY(feed,run_id,source),
  CONSTRAINT evidence_checks CHECK (NOT closure_authority OR (employer_verified AND NOT changed AND collection IN ('success','empty'))));
CREATE INDEX IF NOT EXISTS job_evidence_feed_source ON public.job_employer_evidence(feed,source,recorded_at desc);
CREATE TABLE IF NOT EXISTS public.job_host_cooldowns (
  host text PRIMARY KEY CHECK(host ~ '^[a-z0-9.-]+$'), retry_not_before timestamptz NOT NULL,
  reason text NOT NULL, updated_at timestamptz NOT NULL DEFAULT now());
ALTER TABLE public.job_employer_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.job_host_cooldowns ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.job_employer_evidence,public.job_host_cooldowns FROM PUBLIC,anon,authenticated;
GRANT SELECT, INSERT, UPDATE ON public.job_employer_evidence,public.job_host_cooldowns TO service_role;
CREATE OR REPLACE FUNCTION public.defer_job_host(p_host text,p_until timestamptz,p_reason text)
RETURNS void LANGUAGE sql SECURITY INVOKER SET search_path = '' AS $$
  INSERT INTO public.job_host_cooldowns(host,retry_not_before,reason)
    SELECT lower(p_host),p_until,left(p_reason,80)
    WHERE p_until>now() AND lower(p_host) ~ '^[a-z0-9.-]+[.](myworkdayjobs|myworkdaysite)[.]com$'
    ON CONFLICT(host) DO UPDATE SET retry_not_before=excluded.retry_not_before,reason=excluded.reason,updated_at=now()
      WHERE excluded.retry_not_before>public.job_host_cooldowns.retry_not_before
$$;
REVOKE ALL ON FUNCTION public.defer_job_host(text,timestamptz,text) FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.defer_job_host(text,timestamptz,text) TO service_role;
NOTIFY pgrst, 'reload schema';
