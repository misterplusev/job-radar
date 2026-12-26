# ABET jobs operations

## December 25, 2026 · Independent evidence and recovery

The only production clock remains Cloudflare. After job-radar-pipeline, sports-teams-jobs and sportsbook-scrape, review jobs-audit.yml. The infrastructure and coverage gates fail independently. The tech repository also checks the exact run attempt. Check hosted employer receipts distinguishes prior proof reads from production readbacks. A green evidence check proves persistence only. Read the source counts and check the original publication and delivery receipts.

The shared Workday workflow reads retry deadlines in a separate job, passes only catalog host deadlines to the browser and persists new refusals after collection. Honor Retry-After. Never infer a vacancy count from a deferred, challenged or partial response. Inspect the direct employer evidence separately. Check closure_authority before treating the absence of a known ID as evidence of closure. Supabase job_employer_evidence and job_host_cooldowns are private.

A recovery title must be the original dispatch title plus a space and the word recovery on the same workflow and master branch. Confirm that the previous attempt ended, the queue has no ambiguous prior sends and no other recovery is in progress. A successful replacement can clear an incident but cannot erase the original receipt. Never start another scheduler or sender.

The current boards request active inventory by ID cursor and load historical rows when requested. The default view requires a recent observation. Missing or older than 24 hours, future timestamps beyond five minutes and retention holds belong outside current results. Use Unconfirmed / held and All listings for review. Current listings can still lack detail text. Use the manual read-only consumer-check.yml and board-proof.yml after deployment. All boards share the same job-board-core source.

Only new publishable frontend bindings and private backend keys should be used. Never enable retired API keys or reinstate public application grants. Keep the permanent purge disabled until deletion eligibility is independently established.

## 2026-12-25 UTC · Employer pages

Use [the employer verification guide](../../EMPLOYER_VERIFICATION.md) before reading older instructions. All collectors run in GitHub Actions. The former Space is retired. Check the current provider receipt and the independent employer evidence separately. Keep unconfirmed inventories on hold, including Workday challenges. The workflow for hosted read-only proof has no publishing step.


## 2026-12-16 UTC - employer freshness and retention evidence

See [per-employer preflight](../../runtime/workday/EMPLOYER_FRESHNESS.md). The [hosted regression](https://github.com/misterplusev/job-radar/actions/runs/49875669225) passed. [Teams](https://github.com/misterplusev/job-radar/actions/runs/49875864743) and [robotics](https://github.com/misterplusev/job-radar/actions/runs/49875872845) exercised separate scopes. Inspect provider results before declaring recovery. The read-only jobs audit now includes workday-freshness.json and the 24-hour retention total for robotics and tech. An unavailable supplemental board may still succeed via the direct route. Missing observations stay unknown. On December 16 the 14-day unseen policy closed 503 robotics rows. This reduced active blank counts without confirming vacancies or filling text. Verify exact run receipts and preserve the prior baseline. The [approved export procedure](../../runtime/workday/RECOVERY_14.md) remains conditional.


**Reviewed December 12, 2026 UTC.** Start with [status](STATUS.md), [description recovery and current source access](RECOVERY_20261212.md), [incident log and remaining gaps](REPAIRS_20261212.md), [pre-repair observations](REVIEW_20261211.md), the [registry](scrapers.json) and [execution requirements](AGENTS.md). Earlier receipts remain historical. The safety limits and operator holds still apply.

## Ownership and schedule

One production clock is required. The Cloudflare Durable Object in [worker.mjs](https://github.com/misterplusev/job-radar/blob/127392cf5b3184a3bef1bdf5aa1e6e84939656bc/runtime/cloudflare/worker.mjs#L15) performs a database preflight and dispatches scheduled slots. The five-minute heartbeat is separate from the twelve-hour interval for each feed. All four collectors are dispatch-only. The December 8 extra timer was removed on December 11. The slot is UTC even when the operator or browser displays a different timezone.

| UTC twice daily | Workflow on master | Source → shared database | Consumer and evidence |
|---|---|---|---|
| 00:09 / 12:09 | [Robotics](https://github.com/misterplusev/job-radar/actions/workflows/pipeline.yml) | config/targets.json → jobradar/providers → run.py ingest → robotics_jobs | [Board](https://misterplusev.github.io/robotics-jobradar-board/) · [Dashboard](https://abet-dashboard.vercel.app/?section=jobs&tab=robotics-jobs) · job-radar-receipt |
| 09:37 / 21:37 | [Tech, separate repository](https://github.com/misterplusev/job-radar-tech/actions/workflows/pipeline.yml) | Its own config/targets.json and providers → run.py ingest → tech_jobs | [Board](https://misterplusev.github.io/jobradar-tech-board/) · [Dashboard](https://abet-dashboard.vercel.app/?section=jobs&tab=tech-jobs) · job-radar-receipt |
| 10:23 / 22:23 | [Sports teams](https://github.com/misterplusev/job-radar/actions/workflows/sports-teams.yml) | sports_teams/official_careers_registry.json + sources.json → pipeline_local.py --cloud → team_jobs and team_job_observations | [Pages board](https://misterplusev.github.io/job-radar/) · [Dashboard](https://abet-dashboard.vercel.app/?section=jobs&tab=teams-jobs) · [health](https://misterplusev.github.io/job-radar/health.json) · [coverage](https://misterplusev.github.io/job-radar/coverage.html) |
| 11:00 / 23:00 | [Sportsbook](https://github.com/misterplusev/job-radar/actions/workflows/sportsbook-scrape.yml) and [delivery](https://github.com/misterplusev/job-radar/actions/workflows/sportsbook-deliver.yml) | sportsbook/scripts/providers → sportsbook/scripts/scrape.py → jobs | [Board](https://sportsbook-jobs-dashboard.vercel.app/) · [Dashboard](https://abet-dashboard.vercel.app/?section=jobs&tab=jobs-browser) · sportsbook-scrape-manifest-RUN_ID |

The December 8 migration moved sportsbook careers collection to Actions. Earlier Space launcher, restart and deployment instructions are retired for these jobs. [Watchdog](https://abet-jobs-watchdog.abetco.workers.dev/jobs-health) freshness alone cannot attest source coverage or delivery. Live odds infrastructure is outside this runbook.

The [dashboard module registry](https://github.com/misterplusev/abet-mlb-monitor-widgets/blob/main/src/lib/jobModules.js) maps four tabs to one Supabase project. Follow jobBoardCore.mjs, jobsRuntimeStatus.js and the actual widget imports at the deployed revision. The sportsbook and industry widgets have separate read paths. The independent frontends have their own deploy cycles. Updating the robotics HTML artifact alone cannot prove its hosted board changed.

## Check a cycle without changing production

The [read-only jobs audit](https://github.com/misterplusev/job-radar/actions/workflows/jobs-audit.yml) runs after a same-repository robotics dispatch finishes on master, including failed attempts. An operator can also run it manually on master. Read the per-feed summary and confirm the triggering run. A missed robotics dispatch produces no completion event, so the scheduler heartbeat and manual audit remain necessary. It has no schedule and cannot dispatch scrapers or send notifications. The first step checks the public health reports and Actions metadata. The independent master-only queue step uses the existing cloud database credential for eight bounded queue reads, four source metadata reads and twelve aggregate coverage reads that return at most one ID each. Download the jobs-verification artifact even if a step failed. Keep the two JSON receipts separate.

- jobs-verification.json lists slot matches, delivery matches, workflow versions, scheduler heartbeat and team coverage. A missing module, unreadable data or a heartbeat more than 15 minutes old needs investigation. A manual run with an unrelated label is never proof of recovery.
- jobs-queue-health.json includes total pending, oldest wait in seconds and missing message IDs for the past 24 hours. Even one pending row aged 12 hours triggers a warning. Missing queue age and failed reads are explicit. Inspect younger pending rows for eligibility and active sends before taking action. This report never fetches message contents. Its source_window section compares two sets of the latest provider receipts by count, independently of the exact workflow slot checks. Investigate any repeated empty employer board against its official careers page. In robotics and tech, a repeated zero is a warning. A mixed or stale sample is inconclusive. Use the full manifest for attribution. An empty queue cannot establish that all employers refreshed.
- The audit can fail on a valid partial result. Check the per-step warnings. It does not query the full jobs tables, prove interactive sign-in or inspect every employer. Continue with the following independent checks.

1. Read [scheduler health](https://abet-jobs-scheduler.abetscrape.workers.dev/health), including the body of a 503. Record UTC observation time, paused state, heartbeat, next alarm, overdue entries and per-module slot, dispatch, attempts, run ID, last success and delivery. Match two expected slots against the workflow links above. Compare slot labels, event type, commit and attempt. Reconcile delayed schedule events separately. A manual success counts only for the incident it actually recovered.
2. Open step results and manifests. Distinguish failed preflight, skipped ingestion, successful writes followed by a failed final check and partial sources. Compare every expected source with a fresh receipt. For a Workday catalog require a verified complete listing per board, validated hash and an observation within three hours. A partial catalog cannot authorize closures on missing sites. A redirect, challenge or service interruption is an error even if navigation reported HTTP 200. For teams compare official links, organizations with full and partial coverage, source counts, detail coverage and enrichment backlog separately.
3. Check the corresponding runs table, active table and notification ledger in scrapers.json using authorized read-only access. Capture a consistent ordered inventory with exact count, page size, unique IDs and observation boundaries. If it changes mid-read, reconcile or mark the comparison provisional. Use metadata only for bulk reads. Fetch details for missing or plausible individual matches. Retain previous good rows across failed observations. Check age by employer, closures, additions, reopens and updates.
4. Verify delivery independently. Robotics and tech publish via jobradar/publish.py. Teams use sports_teams/publish_teams.py. Sportsbook writes to sportsbook_job_notifications and the scheduler dispatches the separate run.py deliver workflow for its own slots. Compare eligible new jobs, queued items, pending age, inactive/closed/expired items and acknowledgments. Count distinct Discord message IDs separately from job counts. Multiple jobs can share a message. A successful HTTP response from the board does not establish Discord receipt.
5. Compare at least one recent job per module with both user surfaces and the employer. Check title, stable identity, description, date label, filters and final destination. Use approved cloud checks only for interactive verification. Record blank and short descriptions separately. Check the teams threshold of 80 trimmed characters. Stale or missing descriptions must not remove otherwise visible jobs.
6. Keep personal selections private. For application status require a confirmed submission or employer record tied to the requisition. Never infer it from a local browser mark, an empty shared table or a prepared packet. Keep candidate details, compensation preferences, exclusions and documents out of shared outputs.

## Source ownership and delivery

| Feed | Source completeness and closure rule | Delivery and evidence |
|---|---|---|
| Robotics | 60 configured providers including Gatik, Corvus, Moove and the new Shield Ashby route. Indeed queries are manual leads. Verify all owners of overlapping searches. A partial run can reconcile separately verified single-source listings. | Durable intent precedes the job write. Check active state, posting date within 14 days and the robotics relevance rule. Inspect excluded and deferred counts. |
| Tech | 14 Greenhouse and two Ashby sources. Use the same bounded publisher and completeness rules. | Separate queue and channel. Check posting date within 14 days, exclusions and acknowledgments. |
| Sports teams | Compare 124 organizations with 152 routes. Keep unverified rows. Reconcile detail refresh separately from listing completeness. | The 14-day rule can use first observation when the employer supplies no date. New pending intents have a queue timestamp. Inspect the last publication, Discord outcome and source failures separately. |
| Sportsbook | 24 official providers. Distinguish verified empty from failed and retained. Use date_basis when displaying employer dates. | The separate sender checks active state. Compare the scheduled sender by its own slot. A requested manual handoff requires a successful scrape job. A failed coverage check can follow successful delivery. |

The four legacy application tables in the registry are separate from job_application_marks. The dashboard control keys an authenticated mark by owner, feed and exact URL. Its migration is the PRIVATE_MARKS option in the separate manual schema workflow. TEAM_CLOCK is the independent, additive timestamp migration. Never rerun a schema operation as a collection retry. Do not migrate old anonymous marks into a personal account. Reconcile job identity with the private ledger before declaring a submission.

## Text maintenance and inventory authority

1. In the audit compare active rows, null or empty descriptions and the count without an observation in 24 hours. Pending detail refreshes and undated jobs are different populations. Check the team board for short descriptions and read the production rollup for whitespace-only text. Confirm stored counts after a fix. A green test suite alone cannot confirm delivery or live access.
2. Only when a confirmed backlog requires it, use the [text repair workflow](https://github.com/misterplusev/job-radar/actions/workflows/repair-text.yml) on master. The default preview is read-only for Greenhouse, Ashby and Lever. Fill writes at most 1,500 verified matches. The workday option is a separate live repair for up to 160 attempts per employer. Use it only when access is available. Examine each description-receipt artifact before proceeding. The written count must equal matched, selected records still blank must equal zero, and the total decrease must equal writes. Zero matches during a challenge means there was no repair.
3. The shared Workday reader considers up to three recent digest-verified assets. Each board retains its original three-hour clock. A newer partial snapshot cannot erase another still-fresh board. A valid newer empty board wins. For Boston Dynamics, a verified snapshot takes priority over the public employer search. A corporate observation carries no closure authority or assumed employer date. Compare the source-specific observation and job totals to the [production example](RECOVERY_20261212.md).
4. A challenged request ends access on the affected path. Keep missing data visible until the employer supports access. Preserve existing job and delivery history. For a failed direct source distinguish verification through another authorized listing path from detail access.

## Recovery and change control

- **Release.** Keep the guard test, one clock and one sender per feed. Run the regression workflows on each exact revision before promotion. Keep the main and tech publish.py files in sync, including the pinned normalized SHA. Update registry counts and tests together. Record release IDs, previous deployments and two-slot verification. See [recovery evidence and rollback](REPAIRS_20261212.md).
- **Backlog.** Inspect eligible pending entries and any ambiguous prior sends before resumption. Let the single durable sender recheck active status and reconcile pending rows. Confirm reasons for suppressed or remaining items. Never reset delivered history or replay the full database. Investigate source failures separately even if the queue drains.
- **Provider issues.** Respect challenges and existing browser holds. Prefer official supported sources and bounded retries. Require proof of complete pagination and stable IDs or a verified empty result. Flag partial data, retain last good observations and suppress destructive closure on incomplete sources. Test failed, partial, reopened and legitimately empty sources in cloud fixtures.
- **Clock and budget.** Cloud only. Keep distinct UTC hours, twelve-hour cadence, free-tier limits and preflight. Do not apply schema in ingestion, duplicate description storage or perform broad rewrites. Preserve the 1,500 first-time rewrite cap. Keep storage and transfer as separate measurements. The verifier checks the two most recent slots more than 30 minutes past due. During long runs inspect the workflow for an in-progress attempt.
- **Staging.** [Isolated staging](https://abet-jobs-staging.abetscrape.workers.dev/) uses separate controls. Confirm its actual enabled state before relying on it. No production database, webhook or automatic promotion. Follow [staging operations](20261117_recurring_cloud_staging/2026-11-17%200150%20Recurring%20Staging%20Operations.md). Older browser tests do not grant additional execution authority.
- **Escalation.** Preserve the exact workflow, slot, run ID, error class and last good observation. Report whether ingestion, board, delivery or only coverage failed. Do not issue a second dispatch just because a workflow is red. Check for previous writes, the current in-flight run and any existing delivery handoff. A manual run can send real notifications. Use approved cloud recovery controls only.

## Documentation maintenance

At each release update STATUS.md, scrapers.json and these operating instructions together. Attach a dated receipt with revisions and verification boundaries. Keep historical receipts immutable. Compare registry slots and workflow triggers with source before merging. Refresh the private search inventory from all four tables, including legitimate jobs outside alert windows. Audit missing employers and provider support weekly.

---

## November archive · operating notes

Earlier evidence and release instructions are preserved here. Use the December guidance above for runtime ownership and operations. Safety limits and approval holds continue to apply.


[November 18 four-scraper architecture, deployed accounts, source paths and line counts, database schemas and production repair receipts](https://github.com/misterplusev/sportsbook-jobs-dashboard/tree/codex/jobs-system-reference-20261118/docs/jobs-system/2026-11-18). The package is in the existing private sportsbook repository.

## November 18 cloud recovery and production receipts

The approved full Workday capture accounted for all 19 boards and 1,748 listings. The production release record covers the four source databases, the central incident receipt, real job messages, current detail gaps, the browser permission switch and rollback. [20261118_cloud_scraper_recovery.md](20261118_cloud_scraper_recovery.md).

## Browser compatibility evidence — November 17, 2026, 13:48 Pacific

The operator-approved single cloud browser session completed and closed cleanly: Boston Dynamics and BetMGM Workday both returned actual listing JSON and visible jobs (85 and23 advertised; first20 of each observed). This is first-page compatibility proof, not a complete scrape. An HTTP-only comparison still received explicit security challenges on seven Workday public pages. No production protocol change was deployed from those results.

A full-pagination candidate covering all19 configured Workday boards is prepared; its nine cloud safety fixtures passed, and its browser job was skipped. The first one-test exception is consumed. Another browser launch remains disabled pending an explicit extension under the existing stop rule. [Evidence, scripts, limits and remaining work](20261117_workday_source_repair/2026-11-17%201400%20Browser%20Evidence%20and%20Full%20Listing%20Candidate.md).

## Workday failure-handling repair — November 17, 2026, 03:39 UTC

The tested request-handling and data-integrity repair is released: main/teams `a47faad85f70bf3ea57c853973c1b4ad6bd768e5`, tech `3d5c1e89ecded51fff43dcaca253d65e08b47f98`, sportsbook `03e7f50efd72f94e70f131197d031bce52231320`, existing sportsbook HF Space `e43043fa23fc741eaaf71a902150f64dfab6f550`. Explicit upstream security challenges stop after one response; ordinary transient failures retain bounded retry/backoff and Retry-After handling. Incomplete sportsbook Workday details/pagination now fail the source instead of publishing a partial result. Structured redacted diagnostics are retained in bounded cloud files. Production cadence, database schema and one-sender design are unchanged.

**Full source recovery is NOT proven.** Actual Workday responses contain `CF-Mitigated: challenge` and a security-check page. The new live staging run proves one-request challenge handling and a successful unaffected source, not restored Workday access. Production remains every twelve hours and staging remains isolated. Release cloud suites: 329 passed, four explicitly skipped. The initial approved browser compatibility test has now completed as described above; it is not authorization for additional or recurring browser sessions.

[Exact scripts, full diffs, cloud runs, deployed versions, remaining access block and rollback](20261117_workday_source_repair/2026-11-17%200340%20Workday%20Repair%20Release%20and%20Remaining%20Access%20Block.md). This entry supersedes older statements that the entire Workday candidate is still unpromoted; it does not supersede their evidence that source access failed.

## Recurring isolated staging — November 17, 2026 UTC

A separate cloud staging controller is now enabled: [live status](https://abet-jobs-staging.abetscrape.workers.dev/). Robotics, tech and sports teams validate hourly; sportsbook every four hours, capped at 800 reserved private Actions minutes/month. It runs pinned candidate regression suites and bounded rotating live canaries, keeps its own SQLite-backed Durable Object state, and has no production database or Discord credentials. This is not a full Supabase clone or an all-source scrape every hour. Production remains every twelve hours.

[Staging operations, schema, source paths, budgets and rollback](20261117_recurring_cloud_staging/2026-11-17%200150%20Recurring%20Staging%20Operations.md); [build handoff](20261117_recurring_cloud_staging/2026-11-17%200113%20Staging%20Build%20Handoff.md). Current Workday access failures remain visible; the scoped handling repair above is released. One production clock and one isolated staging clock serve different environments; never let staging dispatch production pipelines.

## Temporary lower cadence from November 17 2026 UTC

Production now runs each scraper every 12 hours: eight scheduled collection runs per day instead of 24 (66.7% fewer). The Cloudflare Durable Object remains the only scheduler. UTC slots: robotics 00:09/12:09; tech 09:37/21:37; sports teams 10:23/22:23; sportsbook 11:00/23:00. The offsets preserve the last pre-change receipts and avoid replaying older slots during the cutover.

The sportsbook launcher reports the same 12-hour schedule with its existing 30-minute grace. It no longer starts a scrape on boot, even if an obsolete RUN_ON_BOOT variable is set. The scheduler preserves completed degraded/failed sportsbook slots across runtime restarts; they are not silently retried. The watchdog keeps its two-hour health-check timer and existing error reporting; its fallback stale threshold is 14 hours. This health-check timer is not a collection schedule.

The initial longer-backoff-only proposal failed its live-source probes and was not promoted at that checkpoint. The later 03:39 UTC release above adds explicit challenge handling, completeness protection and usable diagnostics, proven by scoped cloud regression tests and a live one-request challenge receipt. Source access remains unresolved. Passing retry simulations is not proof of restored source access. All runtime verification executes in the cloud; development workflows receive no production database or Discord credentials.

This reduces scheduled scrape load, not all account consumption. Public board/dashboard reads, monitoring traffic and other projects remain. Supabase monthly transfer is not measured, so this change does not guarantee every free-tier limit. The database measured 287,386,771 bytes at November 17 00:25 UTC. Current provider failures must remain visible.

Exact versions, cloud proof, release scope and rollback: [2026-11-17 0029 Temporary Cadence and Cloud Validation.md](2026-11-17%200029%20Temporary%20Cadence%20and%20Cloud%20Validation.md).


**November operating notes.** Cadence updated November 17, 2026 UTC (November 16 Pacific). Earlier recovery measurements below retain their observation dates. Measurements below retain their own observation dates; the November 14 recovery release has a separate linked evidence record. Older dated reports describe historical state and do not override this runbook.

Documentation audit, November 14 Pacific: [DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md) records current coverage, authoritative sources and remaining gaps. The [fresh source inventory](20261114_documentation_audit/source_inventory/README.md) and [fresh public database dictionary](20261114_documentation_audit/DATABASE.md) supersede the old November 10–13 inventories for their stated scopes. The old generated system reference is historical, not a current operating instruction.

Four scrapers (robotics, tech, sports teams, sportsbook) collect job postings, write them to one shared free database, post new jobs to one Discord channel each, and feed one standalone board each plus one tab each in `abet-dashboard`. Free tiers only: nothing here may depend on a paid plan.

**User requirement reaffirmed November 13, 2026: CLOUD ONLY.** Scrapers, runtime tests, test databases, schedules, persistence, and delivery must execute on cloud infrastructure. The user's machine must have no operational or recovery dependency. Local source inspection and read-only remote API administration are not runtime execution. Do not run local scraper/provider workers or a local PostgreSQL test harness, and do not present local tests as cloud verification. See `AGENTS.md`. The November 13 local shared-engine candidate is undeployed and does not establish production health.

## 1. November system overview

### November 14 recovery release

Workday page recovery is now on production `master`: robotics/teams repository `63c9ab92f96dab48592eba2463f13db60f2e2a5d`, tech repository `4a97502b24ccb74ee70584f0d74f6f2c6aa1c7cf`. Workday retries transient transport/429/selected 5xx/non-JSON responses at most three times, with bounded waits and the existing hard process deadline. A failed later page still fails the source; no partial result is treated as complete.

Eight additive read indexes were applied at 00:23 UTC. All eight production plans used their intended indexes without a Sort node; all four public active/newest queries returned rows. The measured robotics active/newest execution changed from 1,500.503 ms to 67.153 ms, and freshness from 82.364 ms to 5.119 ms. This is measured improvement, not a latency guarantee or proof of the sole historic timeout cause. Database size was 276,589,715 bytes; the new indexes total 2,301,952 bytes.

[Main cloud acceptance](https://github.com/misterplusev/job-radar/actions/runs/43658002855) passed 101 root tests, 72 sports-team tests, eight isolated PostgreSQL plan checks, three live Workday probes and all eight real hosted job views. [Tech acceptance](https://github.com/misterplusev/job-radar-tech/actions/runs/43657285357) completed 78 tests with four scheduler-only tests skipped. Actual Discord message readbacks passed for all four channels; no synthetic messages were sent. Browser evidence confirms working job data and filters, not that every employer has a working logo.

Release evidence, rollback and observation criteria: [November 14 recovery proof](2026-11-14%20Recovery%20Proof.md). Sustained seven-day acceptance is **pending**, not established by one passing run. Full release-verification scrapes use the existing cloud pipelines sequentially; they do not add a clock, sender, timer or cadence change.

Released production runs passed: [robotics 66/66 sources](https://github.com/misterplusev/job-radar/actions/runs/43658612837), [tech 13/13 sources](https://github.com/misterplusev/job-radar-tech/actions/runs/43658969565). Latest regular teams run 43647808774 had 152/152 listing-source routes and 124/124 team/official-career mappings verified. It also had **33 optional detail-enrichment HTTP 403 failures**; source success is not proof that every description was fetched. The scheduler at 00:40 UTC was healthy/unpaused with database OK and no overdue slots. Observation interval: November 15 00:40 to November 22 00:40 UTC; seven-day verdict remains pending.

| | Robotics | Tech | Sports teams | Sportsbook |
|---|---|---|---|---|
| Source repository | `misterplusev/job-radar` (`master`) | `misterplusev/job-radar-tech` (`master`) | `misterplusev/job-radar` (`master`), folder `sports_teams/` | `misterplusev/sportsbook-jobs-dashboard` (`prod/sportsbook-jobs`), private |
| Runs on | GitHub Actions, `pipeline.yml` | GitHub Actions, `pipeline.yml` | GitHub Actions, `sports-teams.yml` | Hugging Face Space (private), `launcher.py` |
| Entry point | `run.py ingest` | `run.py ingest` | `sports_teams/pipeline_local.py --cloud`, then `publish_teams.py --post --limit 0` | `scripts/scrape.py` |
| Started by | the scheduler | the scheduler | the scheduler | the scheduler |
| UTC hours | 00 12, at :09 | 09 21, at :37 | 10 22, at :23 | 11 23, at :00 |
| Jobs table | `robotics_jobs` | `tech_jobs` | `team_jobs` | `jobs` |
| Run receipts table | `robotics_job_scrape_runs` | `tech_job_scrape_runs` | `team_job_scrape_runs` | `job_scrape_runs` |
| Discord delivery ledger | `robotics_job_notifications` (Discord message ID per job) | `tech_job_notifications` (message ID per job) | `team_job_notifications` (message ID per job from November 13, 2026) | `sportsbook_job_notifications` (message ID, channel ID and webhook ID per job) |
| Discord sender (exactly one per module) | `jobradar/publish.py` in the run | the same file (identical copy) in the run | `sports_teams/publish_teams.py` in the run, sending through `send_discord_message()` in `jobradar/publish.py` | workflow `sportsbook-deliver.yml` in `job-radar` (`run.py deliver`, the same `jobradar/publish.py`), started by the scheduler after each sportsbook slot |
| Standalone board | `misterplusev.github.io/robotics-jobradar-board/` | `misterplusev.github.io/jobradar-tech-board/` | `misterplusev.github.io/job-radar/` | `sportsbook-jobs-dashboard.vercel.app` |
| `abet-dashboard` tab | Robotics | Tech | Sports Teams | Sportsbook |

Shared pieces:

- **Database:** Supabase project `abet-app-core`, Free plan, smallest compute: 411 MB of memory (project metrics endpoint, November 12 08:30 UTC). All four scrapers, all four boards and all four dashboard tabs read and write it through its REST API.
- **Scheduler:** Cloudflare Worker `abet-jobs-scheduler`. Source: `runtime/cloudflare/worker.mjs` in `job-radar`. It is the only production clock; the isolated staging controller cannot dispatch production pipelines. No workflow has a cron line and the sportsbook launcher has no timer.
- **Boards and dashboard tabs** read the jobs tables directly from the browser with the public key. If the REST API is down, every board and tab is blank even though the pages load.

## 2. How a run flows

1. Every 5 minutes the scheduler wakes (`tick()` in `worker.mjs`).
2. It reads one row from the database through the REST API (`databaseCheck()`). If that fails, it starts nothing and marks every module `held_database_down`.
3. For each module whose slot is due and has not run: GitHub modules get a `workflow_dispatch` with the slot as input (the run is titled `<prefix> <slot>`); sportsbook gets `POST /api/run?slot=<slot>` on its Space. At most two attempts per slot, 15 minutes apart. A slot never runs twice.
4. The run fetches postings from employers, then writes to the database:
   - robotics and tech (`publish()` in `jobradar/publish.py`): new and changed postings are written in full; unchanged postings get a ten-column refresh (`TOUCH_COLUMNS`). Change is detected by a hash stored in `source_payload.content_hash_v2`.
   - sports teams (`sports_teams/cloud_storage.py`): downloads `team_jobs`, merges, uploads.
   - sportsbook (`publish_to_supabase()` in `scripts/scrape.py`): upserts collected postings and closes only postings that were still open and have disappeared.
5. New postings are announced in Discord and recorded in the delivery ledger (section 2a).
6. The scheduler records the result. `GET /health` on the scheduler shows every module's slot, status and last success.

## 2a. Discord delivery: one system

Deployed November 13, 2026 (cutover 08:11:57–08:12:45 UTC).

- **One sender file.** `jobradar/publish.py` delivers for robotics, tech and sportsbook; the module is chosen with `JOBRADAR_MODULE`. The file is byte-identical in `misterplusev/job-radar` and `misterplusev/job-radar-tech`, and `tests/test_guardrails.py` in each pins its SHA-256, so a change to one copy stops every scrape until both match.
- **One send function.** `send_discord_message()` in that file is the only code that posts a job message. It requests `?wait=true`, waits out HTTP 429 using Discord's `retry_after`, makes at most 8 attempts, and raises unless Discord returns a message ID. Sports teams calls the same function from `sports_teams/publish_teams.py`.
- **One ledger contract.** A job gets a row before it is sent; the row is marked delivered only with the message ID Discord returned. Delivery is at-least-once: if a run dies between Discord accepting a message and the acknowledgement, the next run sends that message again.
- **Sportsbook.** Its scraper runs on a Hugging Face Space that cannot reach Discord. With Space variable `SPORTSBOOK_OUTBOX=1` the scraper writes one `pending` row per new job to `sportsbook_job_notifications` before saving the job, and never posts itself. The scheduler starts `sportsbook-deliver` once per finished sportsbook slot when its secret `SPORTSBOOK_DELIVERY` is `on`. Every new job is announced; there is no posting-age filter, matching the sender it replaced.
- **What each module still decides for itself:** which postings qualify (robotics and tech: dated within 14 days, robotics also its relevance filter; sports teams: its own recency rule in `publish_teams.py`, with its own ledger table shape), and the message wording.
- **The old sportsbook sender is removed.** Cloudflare Worker `abet-jobs-watchdog` (account `ac1a814d…`) no longer contains `announceNewJobs`; it keeps its health check, health alert, `/jobs-health` and relay. Its KV key `last_notified_first_seen_at` is left as the record of the last job it announced: `2026-11-13T03:18:31.445267+00:00`.
- **Never run two senders for one module.** To go back to the old sportsbook sender, follow the rollback in `20261112_2100_common_sender_review\REVIEW.md` section 6: switches off first, cursor handled, then the old Worker version (`dcf53ae2-24fc-4ad1-b08a-f7c6f6f5d3b5`).

## 3. Limits you must not cross

The November outage motivated these controls. The shared regression suite covers the robotics and sportsbook delivery workflows. Enforcement varies by workflow.

| Rule | Why | Enforced by |
|---|---|---|
| One production scheduler. No cron in any workflow, no timer in the launcher. | A second clock starts runs nobody can see or stagger. | `test_no_workflow_has_its_own_timer`; launcher test `test_launcher_has_no_timer_of_its_own` |
| No scraper more often than every 4 hours. | The database has 411 MB of memory. With three scrapers every hour its REST API was down November 11 21:18 to November 12 05:18 UTC and again November 12 15:09 to November 13 02:58 UTC. | `test_no_scraper_runs_more_often_than_every_four_hours` |
| No two scrapers in the same hour. | Two writers at once push the database into swap. | `test_no_two_scrapers_share_an_hour` |
| A scrape never applies schema or reloads the REST schema cache. Schema changes go through the manual `apply-schema.yml` only. | A schema reload on a busy small database left the REST API unable to load its schema. | `test_scrape_workflows_never_apply_schema` |
| Unchanged postings get the light refresh; at most 1,500 first-time rewrites per run; one copy of each description. | Under the old code each run rewrote in full every row it collected. Rows collected per run, from the November 13 run receipts: robotics 17,608, tech 3,766, sports teams 2,247 (written twice per run). The duplicate copies were 184 MB of the 282 MB of description text in `robotics_jobs`, 77 of 109 MB in `tech_jobs` and 47 of 72 MB in `jobs` (measured November 13 03:25 UTC). | `test_backfill_stays_small_and_descriptions_are_stored_once`, `tests/test_write_volume.py` |
| The scheduler checks the database before starting anything. | During the outage every slot was still dispatched into a database that could not answer. | `test_scheduler_checks_the_database_before_starting_runs`; `runtime/cloudflare/test_guardrails.mjs` |
| Database under 500 MB. | Free plan limit. | `verify_all.py` reports it as a problem when over |
| Do not add columns or tables that store the description again, and do not select `description` in list queries. | Size and the 5 GB monthly data-transfer limit. | Review |

Free-tier limits are from each provider's documentation, read November 12, 2026. "Our use" is measured unless it says otherwise:

| Account | Limit | Our use |
|---|---|---|
| Supabase database size | 500 MB | See `verify_all.py` |
| Supabase data transfer | 5 GB a month | **Not measured.** It is shown only on the Supabase organization Usage page; the API does not return it |
| Supabase compute | smallest size, shared CPU | 411 MB of memory (metrics endpoint, November 12 08:30 UTC); one scraper per hour |
| GitHub Actions | free on public repositories; 2,000 minutes a month on private ones | Three public workflows. Run times measured November 13: robotics 6 min 1 s and 2 min 59 s, tech 1 min 51 s, sports teams 4 min 35 s |
| Cloudflare Workers | 100,000 requests a day | One scheduler tick every 5 minutes (code). Daily request count not measured |
| Hugging Face Space | free CPU Space | Two scheduled runs a day from November 17 UTC. Run times measured November 13: 177 s, 189 s, 196 s, 179 s |
| Discord | enforced by HTTP 429 with `retry_after`, which every sender obeys | 5 jobs per message, 2.1 seconds between messages (code) |

## 4. How to check that everything works

Run acceptance checks on the existing GitHub-hosted workflows, or inspect their latest results. These are manually dispatched checks with no cron and no new sender:

```
gh workflow run recovery-proof.yml -R misterplusev/job-radar --ref master
gh workflow run recovery-proof.yml -R misterplusev/job-radar-tech --ref master
```

The main workflow checks recovery behavior, isolated cloud PostgreSQL plans, three actual Workday sources, actual Discord messages, and the eight live board/dashboard views. Tech has its own regression and Discord readback workflow. Download `cloud-recovery-proof` artifacts for the JSON receipts and actual screenshots. They read production but do not publish jobs or send test messages. Run the main browser workflow once at a time; it closes its single browser in `finally` and has a 35-minute job ceiling.

These checks do not by themselves prove every employer was scraped on the latest production run. Also inspect the actual pipeline manifests/source receipts, Supabase run and delivery rows, scheduler health and database size. The old local `tools/verify_all.py` is a historical read-only audit utility with incomplete sportsbook ledger coverage; it is not the cloud acceptance command and must not be presented as full cloud verification.

Places to look by hand:

| What | Where |
|---|---|
| Is the database up | Supabase dashboard, project `abet-app-core`. Table Editor shows every table live. |
| Scheduler state | `https://abet-jobs-scheduler.abetscrape.workers.dev/health` (HTTP 200 = healthy, 503 = something listed under `overdue`) |
| Robotics and teams runs | `github.com/misterplusev/job-radar/actions` |
| Tech runs | `github.com/misterplusev/job-radar-tech/actions` |
| Sportsbook runs | the Space's `/api/health` (private; `tools/deploy_space.py health`) |
| What reached Discord | `robotics_job_notifications`, `tech_job_notifications` (state, `delivered_at`, `discord_message_id`), `team_job_notifications` |

Reading the scheduler's statuses: `success`, `in_progress`, `awaiting_run` (asked, not yet visible), `deferred_running` (an earlier run is still going), `held_database_down` (circuit breaker), `failure`/`cancelled`/`degraded`/`failed` (the run ended badly; the next slot tries again), `error` (the scheduler could not reach GitHub or the Space).

Things that look wrong but are not:

- `team_job_notifications` has 773 `pending` rows (November 13 04:34 UTC). Sports teams only announces postings that are recent; older ones stay `pending` and are never sent.
- A sports-teams run is marked failed if any single team source fails, even though everything else was saved and announced. Check the run log for `[SOURCE] ... fail`.
- On November 13 at 06:27:43 UTC the scheduler reported `healthy` with all four modules having completed a scheduler-started run on the 4-hour cadence.
- After a failed slot the scheduler keeps showing that failure until the module's next slot, even if someone ran it successfully by hand in between. `last_success` is the field to trust.

## 5. Operating it

All commands are in `D:\abet_ops\jobs_scrapers\tools\` and read credentials from the local credential files; none prints a secret.

| Task | Command |
|---|---|
| Pause every scraper | `python jobs_ops.py sched pause` |
| Resume | `python jobs_ops.py sched enable` |
| Scheduler state | `python jobs_ops.py sched health` |
| Database health | `python jobs_ops.py supa health` |
| Restart the database (free; on November 13 the restart was requested at 02:52:44 UTC and all services were healthy at 02:58:11) | `python jobs_ops.py supa restart`, or Supabase dashboard → Project Settings → General → Restart project |
| Run one GitHub scraper now | `gh workflow run pipeline.yml -R misterplusev/job-radar --ref master -f scheduler_slot=manual-<time> -f trigger_source=operator` (tech: `-R misterplusev/job-radar-tech`; teams: `sports-teams.yml`) |
| Read-only SQL | `python jobs_ops.py sql "select ..."` |
| Back up a table to D: | `python backup_table.py <table> <folder>` |
| Deploy the scheduler | `python deploy_worker.py before`, then `python deploy_worker.py upload <worker.mjs from the commit> <commit>` |
| Deploy to the sportsbook Space | `python deploy_space.py before`, then `python deploy_space.py upload "<message>" <local file>=<path in Space>` |
| Sportsbook sender switches | `python sportsbook_switches.py status`; `outbox on|off`; `delivery on|off` |
| Read the sportsbook Worker (code, timer, KV) | `python abetco_worker_read.py <receipts folder>` |
| Deploy or roll back the sportsbook Worker | `python deploy_watchdog.py before|upload|rollback …` |

Rules for changes:

1. Change code in the repository, run the tests, commit, push. Robotics, tech and teams run from `master` on their next slot; nothing else to deploy.
2. The scheduler and the Space do not deploy from a push. Deploy them from the exact committed file with the commands above; both commands verify the deployed file matches.
3. To change the schedule, edit `MODULES` in `worker.mjs` **and** `SCHEDULE_EVERY_HOURS` / `SCHEDULE_HOUR_OFFSET_UTC` in the sportsbook `launcher.py` (it only describes the cadence for its health report). Execute the scheduler Node tests and Python regression suite in GitHub-hosted CI, never locally. Section 3 still applies.
4. Deploying the Space restarts it. Since November 17, the launcher does **not** scrape on boot, even if an obsolete `RUN_ON_BOOT=1` variable exists. Deploy only when no production scraper is running; verify the running revision, cadence and health after restart. The next collection is started by the existing scheduler.
5. Never run a manual scrape while another scraper is running. Check the scheduler first.

Scheduler settings (Cloudflare Worker secrets): `GITHUB_TOKEN`, `CONTROL_TOKEN` (for pause/enable/tick), `SPORTSBOOK_SPACE_URL`, `SPACE_READ_TOKEN`, `SPACE_RUN_TOKEN` (equals the Space's `RUN_TOKEN`), `SUPABASE_URL`, `SUPABASE_ANON_KEY` (the public key; turns the circuit breaker on), `SPORTSBOOK_DELIVERY` (`on` starts the sportsbook delivery workflow after each sportsbook slot), `ALERT_WEBHOOK` (optional Discord webhook; when set, one message after 15 minutes of bad health, a reminder every 6 hours, one on recovery).

## 6. When something is wrong

| Symptom | Likely cause | Do this |
|---|---|---|
| Boards and dashboard tabs are empty; pages load | REST API down | `jobs_ops.py supa health`. If `rest` or `db` is unhealthy for more than 15 minutes: `sched pause`, `supa restart`, wait for all three services healthy, `sched enable`. |
| Scheduler shows `held_database_down` | Circuit breaker; same as above | Same as above. Runs resume by themselves when the database answers. |
| One module `failure` once | An employer site or a transient error | Nothing; the next slot retries. Read the run log if it repeats. |
| One module failing every slot | A source parser broke or a secret expired | Read the run log (`[SOURCE]`, `[PUBLISH]`, `[DISCORD]` lines). Fix in the repository. |
| Scheduler `error: Space 401/403/404` | The Space is private and the read token or run token is wrong | Reset `SPACE_READ_TOKEN` / `SPACE_RUN_TOKEN` on the Worker and `RUN_TOKEN` on the Space. |
| Scheduler `scheduler heartbeat` overdue | The Worker's alarm stopped | `sched enable` re-arms it. |
| Jobs are saved but nothing reaches Discord | Check eligible pending rows, sender run and webhook before assuming a credential issue | Robotics/tech/teams: their workflow and Discord secret. Sportsbook: `sportsbook-deliver.yml` in `job-radar`, its Discord secret and `sportsbook_job_notifications`; the watchdog is no longer a job sender. |
| Database over 500 MB | Something is storing more than it should | `verify_all.py` lists the largest tables. |

Do **not** respond to a slow database by retrying runs or raising the cadence. Pause first.

## 7. What happened on November 11–12, 2026

| UTC | Event |
|---|---|
| Nov 10 and before | GitHub run history shows robotics, tech and teams completing between 3 and 5 runs a day under hourly cron lines; sportsbook was scheduled 8 times a day. |
| Nov 11 05:17 | Commit `94ec045` moved dispatch to the Cloudflare scheduler **every hour** for robotics and tech (teams from 08:00), kept a schema-apply step in every run, and every run rewrote in full every row it collected (per run on November 13: robotics 17,608, tech 3,766, sports teams 2,247 written twice). |
| Nov 11 15:23 | First failed run. 21:18: the REST API could no longer load its schema; everything returned 503/504. |
| Nov 12 05:18 | Recovered on its own; failed again from 15:09. |
| Nov 12 19:34–19:50 | Seven fixes deployed (3-hour stagger, light writes, no per-run schema step, Padres parser, sportsbook active-only deactivation). The database was already down, so none could be proven. |
| Nov 13 02:52 | Scheduler paused, database restarted. 02:58: healthy. |
| Nov 13 02:59–03:36 | All four scrapers run and succeed. One scheduler for all four at a 4-hour cadence deployed, with the database circuit breaker. Duplicate description copies removed: database 1,296 MB → 909 MB at 03:39 UTC. |
| Nov 13 07:34 | Database 979,971,219 bytes: `abet_metrics` 727,007,232, `jobs_backup_20261007` 44,613,632, the four job tables 176,488,448 together. The job tables have grown since the 03:39 reading. |
| Nov 13 20:08 | `abet_metrics` emptied on the operator's instruction after the D: copy was matched against every live row. Database 994,929,811 -> 267,955,347 bytes. It was old monitoring data written by the Worker `abet-metrics-collector` until July 14, 2026; nothing read or wrote it. `jobs_backup_20261007` (44,613,632 bytes) remains. |

What the evidence shows:

- From November 11 the scheduler started robotics, tech and sports teams every hour. GitHub run history shows 3 to 5 completed runs a day for each before that.
- Logged row upserts by the robotics and tech production steps: 77,466 on November 10 and 312,957 on November 11 (robotics 66,261 → 249,184; tech 11,205 → 63,773). The schema-application step started 7 times on November 10 and 45 times on November 11. Counted from 59 workflow log archives; one tech run had no archive. Source: `D:\abet_ops\jobs_scrapers\20261112_usage_audit\historical_upsert_audit.json`.
- The database logs then show statement timeouts, the REST API unable to load its schema, and heavy swapping.
- The fixes deployed on November 12 at 19:34–19:50 UTC did not bring the database back; it answered again only after the scheduler was paused and the project restarted at 02:52 UTC on November 13. Subsequent initial recovery runs succeeded. November 14 then had two robotics Workday failures and intermittent query timeouts; the release note above records the targeted correction and current evidence.

What is not established: which single operation started the failure, and how much each one contributed. Read-only mode was never on (checked November 13 07:34 UTC) and the monthly data-transfer figure has not been measured, so "the free allowance ran out and Supabase shut it off" is **not** the diagnosis.

At the time nothing limited cadence, nothing checked the database before starting runs, nothing alerted, and sportsbook kept a separate clock. Section 3 addresses each of those.

## 8. Known gaps

- **Sports teams keeps its own queue and ledger shape.** It sends through the shared function and records message IDs, but which postings qualify is decided in `publish_teams.py` and its ledger is `team_job_notifications (url, status, delivered_at, discord_message_id)`, not the `(company, job_url, payload, state)` shape of the other three.
- **Two copies of the sender file.** Robotics and tech are separate repositories; the copies are held identical by the hash test, not by being one file.
- **Sports teams rewrites its whole table twice per run** (2,247 rows on November 13 03:03 UTC). Its run took 4 min 35 s with the database healthy throughout.
- **The sportsbook board downloads every description of every sportsbook job on each visit.** It should request descriptions on demand.
- **Four sportsbook tests fail** (`test_rebet_*`), and did before these changes. They reach the live Rebet page.
- **The scheduler's Space read token** is the existing Hugging Face token. A read-only token for just that Space would be tighter.
- The sportsbook Space's `BUNDLE_MANIFEST.json` no longer matches the deployed files; the Git commit named in each Space commit message is the source of truth.

## 2026-12-25 · Production checks after cutover

Check [scheduler](https://abet-jobs-scheduler.abetscrape.workers.dev/health) for dispatch and [provider evidence](https://abet-jobs-scheduler.abetscrape.workers.dev/jobs-health) for sportsbook coverage. Require a fresh check, a complete 24-source cycle and healthy delivery. A successful fetch alone does not verify the body. The dashboard production VITE_JOBS_HEALTH_URL must match the active endpoint before a guarded build. Earlier abetco watchdog procedures are historical. On this Worker's pinned runtime, reject redirects manually without sending the API key onward.

The audit reports the latest last_seen_at stored on an active job separately from the provider timestamp and scheduler workflow success. Sportsbook and team windows must each have one run ID and distinct providers. For every feed, verify the exact run ID and attempt in evidence-check.yml. Inspect coverage and infrastructure failures independently. A public release contains only complete Workday boards. Check refusal timestamps and job_host_cooldowns before any recovery. A disabled purge stays disabled pending confirmation of historical closures.

Only an authenticated owner can persist a mark. Export local team marks in the original browser and review exact matches on the private dashboard. Do not assume a missing mark means the user has never applied.

### Workday scheduling boundary (Dec 25)
Teams requests 13 club sites. Robotics requests three. The sportsbook slot reads its three Workday sites via the employer adapters, with any valid supplemental cache still usable. Do not prefetch them from the teams slot 37 minutes earlier. Shared retry deadlines survive all runs. Inspect the 19-site audit separately from live provider outcomes. A plan with no eligible sources skips the browser job. An empty manual source argument selects the full catalog.

### Impulse Space date verification
The corporate careers page controls inventory. Pinpoint supplies the linked descriptions. Its public JSON list omitted posting dates in the December 25 check. The detail reader accepts a single unambiguous JobPosting.datePosted on a directly linked HTTPS detail page. It rejects mismatched URLs, future or ambiguous times, redirects, and missing dates. It does not substitute a deadline or discovery time. Only the cloud workflow loads the existing dates from the public board. Omit enrichment if that cache fails. Read at most 20 unknown dates per normal run within 55 seconds, serially, stopping on refusal or unexpected detail content. Existing dated rows require no detail fetch. An older row getting a date is not a new listing. Audit date coverage separately from source totals.

### Successful recovery and scheduler observation
A workflow_run audit of a successful tagged slot recovery checks the timestamp of the last scheduler read. If the tick predates completion, it waits until 15 seconds after the next five-minute boundary, at most 315 seconds. Other runs and failed collections have no added wait. The normal audit reads live state again and preserves all alarms, including an overdue scheduler, failed delivery, and provider failures. See recovery-tick.json in the audit artifact for the initial timing. Manual audits always inspect current state immediately.

### Optional Workday reads after an employer refusal
Before dispatching supplemental reads, fetch the current retry state from the private host registry. A current deadline holds the host. For 24 hours after an access_refused deadline expires, ordinary preflights omit the redundant browser request for that host (regular_reader_only). The normal public employer reader checks the live deadlines again before fetching. No route, identity, transport or request quota is added. No repeated attempts during the hold. An explicit zero-minute preflight can still force an eligible supplemental refresh. A completely held or omitted scope cannot dispatch an empty sources parameter. The same 19 inventory checks remain in the audit. The club workflow covers 13, robotics three, sportsbook three through its existing adapters.

### Robotics Discord alerts · December 26, 2026
The robotics collector makes its decision after publication and the normal new-job sender finish. A failed publish, failed delivery, missing source telemetry or less than 75% source completion still takes the failure path. Do not convert a fatal exit to a passing workflow.

When publication succeeds with partial coverage at or above the threshold, the manifest stays degraded and the independent coverage audit remains in force. Check the provider list, error and coverage_notice in latest_manifest.json. The collector compares affected provider IDs with the last complete set of production receipts in job_employer_evidence. A changed set gets one amber update with all mentions disabled. A repeated set is logged only. If history is incomplete or unavailable, check the run warning and receipt rather than inferring recovery. No recovery post or extra schedule. Investigate notice_failed separately. Successful listings and the safeguards on unavailable sources do not depend on this notice.
