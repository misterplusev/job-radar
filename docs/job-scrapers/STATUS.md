# Jobs pipeline status · December 25, 2026 UTC

## Employer verification

Coverage remains degraded. Each feed now records employer page checks and route-level reconciliation evidence. See the [operating guide](../../EMPLOYER_VERIFICATION.md). The new hosted evidence workflow uses no production credentials. Review the next production receipts separately for persistence and delivery. Earlier entries below describe historical runs.


## 2026-12-16 UTC - employer freshness and retention evidence

See [per-employer preflight](../../runtime/workday/EMPLOYER_FRESHNESS.md). The [hosted regression](https://github.com/misterplusev/job-radar/actions/runs/49875669225) passed. [Teams](https://github.com/misterplusev/job-radar/actions/runs/49875864743) and [robotics](https://github.com/misterplusev/job-radar/actions/runs/49875872845) exercised separate scopes. Inspect provider results before declaring recovery. The read-only jobs audit now includes workday-freshness.json and the 24-hour retention total for robotics and tech. An unavailable supplemental board may still succeed via the direct route. Missing observations stay unknown. On December 16 the 14-day unseen policy closed 503 robotics rows. This reduced active blank counts without confirming vacancies or filling text. Verify exact run receipts and preserve the prior baseline. The [approved export procedure](../../runtime/workday/RECOVERY_14.md) remains conditional.


## Current production snapshot at 16:50 UTC

[Recovery log, implementation and rollback](RECOVERY_20261212.md) · [Operating instructions](RUNBOOK.md)

**237 of 252 routes verified.** The [independent audit](https://github.com/misterplusev/job-radar/actions/runs/48999788445) and a read-only Supabase check at 16:49 UTC agreed. The [scheduler](https://abet-jobs-scheduler.abetscrape.workers.dev/health) was unpaused and ticked at 16:50 UTC. Its degraded HTTP 503 correctly lists the failed robotics and team executions. The two-slot audit also retains previous-slot failures until they roll out of the window. All four queues had zero pending alerts and zero missing Discord IDs on deliveries in the preceding 24 hours. One robotics message was acknowledged during recovery after 16:00 UTC.

| Latest production runs | Verified routes | Active | Blank descriptions | Unconfirmed over 24h |
|---|---:|---:|---:|---:|
| [Robotics](https://github.com/misterplusev/job-radar/actions/runs/48999418775) | 58/60 | 14,051 | 609 | 517 |
| [Tech](https://github.com/misterplusev/job-radar-tech/actions/runs/48958650123) | 16/16 | 5,575 | 0 | 0 |
| [Sports teams](https://github.com/misterplusev/job-radar/actions/runs/48998097566) | 139/152 | 1,432 | 65 | 92 |
| [Sportsbook](https://github.com/misterplusev/job-radar/actions/runs/48999423134) | 24/24 | 787 | 0 | 0 |
| **All feeds** | **237/252** | **21,845** | **674** | **609** |

Blank descriptions fell by 6,631 (90.8%) while the active inventory grew by 336. This is a net change across moving inventories. The 609 unconfirmed rows overlap other counts. Treat those rows as last-known information and verify the employer link before recommending any application.

**14 Workday-associated inventory failures remain, down from 18.** AutoStore and Rockwell Automation returned access challenges. Team routes still failing or deferred were AMB Sports & Entertainment, Braves, both Cubs boards, both Marquee boards, Mariners, Mets, Rangers, MLSE, Tigers and Red Wings. The separate San Diego Padres Hireology error brings the total to 15. The Hawks and both previously failing sportsbook routes recovered. Boston Dynamics has a verified employer listing path while direct Workday access remains unproven.

**637 of 674 blanks are tied to Workday listings.** These include Rockwell Automation 461, Boston Dynamics 106, AutoStore 41 and sports teams 29. The other 37 are TeamWork Online 32, True North 3, Cleveland Browns 1 and Shield AI 1. These counts exclude short nonempty descriptions.

## Earlier snapshot at 09:15 UTC

The following baseline is preserved to compare the recovery.  Production observations through 09:15 UTC. [Incident log and rollback](REPAIRS_20261212.md) · [Runbook](RUNBOOK.md) · [Before repair](REVIEW_20261211.md) · [Scheduler health](https://abet-jobs-scheduler.abetscrape.workers.dev/health) · [Read-only cloud audit](https://github.com/misterplusev/job-radar/actions/workflows/jobs-audit.yml).

One Cloudflare scheduler dispatches four collectors. The second timer has been removed, the heartbeat is active and all four senders have acknowledged deliveries. The [two-slot audit](https://github.com/misterplusev/job-radar/actions/runs/48955144221) found no GitHub cron drift or missing slots. Three feeds reported source failures. The scheduler returns a degraded result until successful executions replace the failed ones. The tech audit passed both slots.

| Latest production observation | Successful route receipts | Active rows | Blank text | Seen over 24h ago | Jobs with message IDs | Distinct messages | Pending |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Robotics](https://github.com/misterplusev/job-radar/actions/runs/48953543999) | 57/60 | 13,720 | 6,944 | 972 | 531 | 108 | 0 |
| [Tech](https://github.com/misterplusev/job-radar-tech/actions/runs/48881004046) | 16/16 | 5,572 | 0 | 0 | 65 | 13 | 0 |
| [Sports teams](https://github.com/misterplusev/job-radar/actions/runs/48954961672) | 139/152 | 1,430 | 300 | 118 | 51 | 11 | 0 |
| [Sportsbook](https://github.com/misterplusev/job-radar/actions/runs/48952530706) | 22/24 | 787 | 61 | 0 | 74 | 16 | 0 |
| **Total** | **234/252** | **21,509** | **7,305** | **1,090** | **721** | **148** | **0** |

The four read-only aggregates were taken sequentially. Source totals count configured routes. Active totals count database listings. Delivery totals count notification rows. Overlapping routes and cross-feed jobs can refer to the same employer or opening. Rows marked active include the last good observation of inaccessible sources. Age uses last_seen_at. A recent timestamp can predate a failed attempt. Blank means null or whitespace only. Delivery counts start December 11 at 20:41 UTC and include scheduled runs and authorized recovery. They exclude expired and inactive intents. No delivered row in this window lacked a Discord message ID. The outbox checks include all pending rows regardless of age.

### Outstanding at 09:15 UTC

- **Robotics.** Boston Dynamics, AutoStore and Rockwell Automation account for 596 held rows. Two overlapping Amazon searches account for 376 others awaiting reconciliation. The new ownership rule requires complete evidence from both. Check the next live manifest for cleanup holds and deferred description writes. SpaceX alone accounts for 3,470 blanks. The old Shield AI route returned success with zero postings. The [replacement board](https://jobs.ashbyhq.com/shield) returned [706 unique jobs in a hosted check](https://github.com/misterplusev/job-radar/actions/runs/48956395811). The release replaces Lever with Ashby. These jobs are excluded from the production totals until the next ingest. The first-time rewrite cap remains 1,500 per cycle.
- **Teams.** [Health](https://misterplusev.github.io/job-radar/health.json) and [coverage](https://misterplusev.github.io/job-radar/coverage.html) reported 124/124 career links, 113 organizations with every route verified, four partial and seven unverified. The 13 remaining Workday failures span AMB Sports & Entertainment, Braves, Cubs (two routes), Mariners, Mets, Rangers, Marquee 360, Marquee Development, Hawks, Maple Leaf Sports & Entertainment, Tigers and Red Wings. All ADP routes recovered. The second publication reported 1,129 descriptions of at least 80 characters, one short and 300 blank. Its enrichment backlog of 138 is a separate population. The run reused cached details.
- **Sportsbook.** 21 providers returned listings and Chalkboard verified zero. BetMGM and Betway did not return usable listings. The database retained 28 and 25 prior openings respectively alongside 734 published records. All four Rebet listings refreshed. Reconfirm the next provider manifest separately from [delivery](https://github.com/misterplusev/job-radar/actions/runs/48952791636).
- **Access and verification.** All 18 explicit route failures were on Workday. A further successful but empty Lever receipt was obsolete, as described above. A separate supplemental collection of 19 sites is not an additional 19 failed providers in the table. Keep the original timestamps and resume checks only through approved sources. The dashboard owner controls were tested in the database and in signed-out rendering. An authenticated production browser interaction remains untested.

The next checks planned at the time were tech at 09:37, teams at 10:23, sportsbook at 11:00 and robotics at 12:09 UTC. Use the live receipts for any later decision. The [queue and source audit](https://github.com/misterplusev/job-radar/actions/runs/48956631952) independently confirmed no pending alerts or missing delivery IDs in the prior 24 hours. The [read-only audit](https://github.com/misterplusev/job-radar/actions/workflows/jobs-audit.yml) is configured to run on completion of each robotics workflow and is available manually. It has no timer or sender of its own.
