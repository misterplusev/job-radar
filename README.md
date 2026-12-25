# Robotics Job Radar

## Employer verification · 2026-12-25 UTC

The scheduled collector checks each registered employer page and records source-specific closure authority. See the [operator guide](EMPLOYER_VERIFICATION.md) for evidence levels, cloud verification, known gaps and recovery. A successful provider request alone cannot authorize missing-job cleanup.


**December 12, 2026.** [Production status](docs/job-scrapers/STATUS.md) · [operations](docs/job-scrapers/RUNBOOK.md) · [repair log](docs/job-scrapers/REPAIRS_20261212.md).

The production Cloudflare scheduler dispatches four GitHub Actions collectors, each twice daily. The duplicate timer was removed. Robotics ingestion and sportsbook delivery resumed. Workday coverage remains partial. Use the [cloud audit](https://github.com/misterplusev/job-radar/actions/workflows/jobs-audit.yml) and source receipts to distinguish retained listings from fresh observations.

Providers execute in bounded subprocesses and incomplete HTTP/pagination results
raise errors. Cleanup uses request-size-bounded batches and confirmed update counts.
Partial runs preserve unverified rows and allow cleanup only on proven sources.
Notifications use an RLS-protected persistent queue; delivery is acknowledged after
Discord returns a message ID. Existing listings are not mass-replayed. Delivery is
at-least-once if acceptance succeeds but the acknowledgement is lost.

Run receipts are uploaded as `job-radar-receipt`, including
`data/runtime/latest_manifest.json`. Inspect provider completeness and delivery
totals, not just the workflow icon. The scheduler source and pause/rollback runbook
live in `misterplusev/job-radar/runtime/cloudflare` and its shared scraper docs.


Production: employer careers / official ATS sources -> Python ingestion -> Supabase -> searchable board and Discord job alerts.

See [shared documentation](docs/job-scrapers/README.md) for architecture, safety constraints and historical release records.

## Current production

- Repository default branch: `master`; workflow `.github/workflows/pipeline.yml`.
- Cloudflare dispatches robotics at 00:09 and 12:09 UTC. The robotics workflow has no GitHub timer.
- Entry point: `python run.py ingest`; then `python run.py render --out out/dashboard.html` uploads a workflow artifact.
- Targets: `config/targets.json`; providers in `jobradar/providers/` include Greenhouse, Lever, Ashby, Amazon and Workday.
- Tables: `robotics_jobs`, `robotics_job_scrape_runs`, `robotics_applications`; view `robotics_jobs_with_applied` in the shared Supabase project.
- Board: [Robotics jobs](https://misterplusev.github.io/robotics-jobradar-board/). Its static frontend is a separate board repository; rendering the workflow artifact does not redeploy it.
- Keep credentials in approved cloud secrets. Schema changes use the separate manual workflow.

The signed-in dashboard uses owner-scoped job_application_marks, separate from the legacy tables. Indeed queries are manual leads. Robotics relevance and posting-age checks apply to alerts. Collected employer jobs remain searchable. The durable robotics_job_notifications ledger preserves pending and acknowledged deliveries. Check outstanding rows before a recovery.

## Working on the code

Use hosted execution and tests only. Read the workflow, current provider source, module schema and applicable local instructions before running commands. `run.py ingest` can write production and send alerts when secrets are present; it is not a read-only inspection. `db/apply_schema.py` applies SQL. Preserve local uncommitted work.

Optional scoring, LLM judging and resume/cover-letter generation code remains in this repository. Those commands are separate from the scheduled ingestion workflow and are not automatically run in production. A generated document or board checkbox is not an application submission.

This repository is public. Keep credentials, personal skills matrices, resumes and private application records out of new commits and public artifacts. Never put service-role keys in a frontend. Preserve employer evidence and immutable discovery dates.

The separate [sports teams module](sports_teams/README.md) shares this repository but has its own workflow, table namespace, publisher and board.
