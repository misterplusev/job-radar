from datetime import datetime, timezone, timedelta
from pathlib import Path
import runpy
import unittest

DOCS = Path(__file__).resolve().parents[1] / "docs/job-scrapers"
inspect = runpy.run_path(str(DOCS / "verify_queues.py"))["inspect"]
heartbeat = runpy.run_path(str(DOCS / "verify_scrapers.py"))["heartbeat_warnings"]
NOW = datetime(2026, 12, 12, 9, tzinfo=timezone.utc)


class QueueProof(unittest.TestCase):
    def test_one_item_is_enough_to_detect_lag(self):
        def fetch(table, params):
            self.assertEqual(table, "team_job_notifications")
            if params["status"] == "eq.pending":
                self.assertEqual(params["select"], "pending_since")
                return 1, [{"pending_since": (NOW-timedelta(hours=12)).isoformat()}]
            self.assertIn("discord_message_id.is.null", params["or"])
            return 1, [{"delivered_at": NOW.isoformat()}]
        result = inspect("sports_teams", NOW, fetch)
        self.assertEqual(result["warnings"], ["pending_at_least_one_cycle", "missing_discord_ack"])

    def test_unknown_age_or_empty_queue(self):
        for feed in ("sportsbook", "robotics", "tech"):
            def fetch(table, params):
                return (1, [{"created_at": None}]) if params["state"] == "eq.pending" else (0, [])
            self.assertEqual(inspect(feed, NOW, fetch)["warnings"], ["unknown_pending_age"])
            self.assertEqual(inspect(feed, NOW, lambda *a: (0, []))["warnings"], [])

    def test_missing_or_stale_heartbeat_is_unknown(self):
        self.assertIn("missing_module_receipt", heartbeat({}, "robotics", NOW))
        state = dict(paused=False, overdue=[], modules={"tech":{"slot":"2026-12-11T21:37:00Z"}},
                     last_scheduler_tick=NOW.isoformat())
        self.assertFalse(heartbeat(state, "tech", NOW))
        state["last_scheduler_tick"] = (NOW - timedelta(minutes=16)).isoformat()
        self.assertIn("invalid_scheduler_tick", heartbeat(state, "tech", NOW))

    def test_zero_recheck_is_separate_from_delivery_health(self):
        window = runpy.run_path(str(DOCS / "verify_queues.py"))["source_window"]
        cfg = dict(id="robotics", runs_table="robotics_job_scrape_runs", expected_sources=1)
        rows = [dict(provider="old:board", status="success", job_count=0, created_at=NOW.isoformat())]*2
        result = window(cfg, NOW, lambda *a: (2, rows))
        self.assertEqual(result["repeated_empty"], ["old:board"])
        self.assertIn("check_empty_employer_board_for_move", result["warnings"])
        rows[0] = dict(rows[0], provider="new:board", job_count=22)
        self.assertEqual(window(cfg, NOW, lambda *a: (2, rows))["warnings"], [])
        self.assertIn("stale_or_mixed_provider_window", window(cfg, NOW+timedelta(hours=14), lambda *a:(2, rows))["warnings"])
        team_cfg = dict(id="sports_teams", runs_table="team_job_scrape_runs", expected_sources=1)
        team_rows = [dict(provider="tw:board", status="success", job_count=0, created_at=NOW.isoformat())]*2
        self.assertIn("check_empty_employer_board_for_move", window(team_cfg, NOW, lambda *a:(2, team_rows))["warnings"])

    def test_completion_audit_cannot_dispatch_or_publish(self):
        workflows = DOCS.parents[1] / ".github/workflows"
        audit = (workflows / "jobs-audit.yml").read_text()
        owner = (workflows / "pipeline.yml").read_text().splitlines()[0].split(": ",1)[1]
        self.assertIn("workflows: [" + owner + ", sports-teams-jobs, sportsbook-scrape]", audit)
        self.assertIn("types: [completed]", audit)
        self.assertIn("branches: [master]", audit)
        self.assertIn("head_repository.full_name == github.repository", audit)
        for unwanted in ("DISCORD_", "actions: write", "contents: write", "download-artifact", "cron:", "run.py ingest"):
            self.assertNotIn(unwanted, audit)

    def test_summary_never_shows_unknown_data_as_zero(self):
        render = runpy.run_path(str(DOCS / "summarize_audit.py"))["summary"]
        feeds = ("robotics", "tech", "sports_teams", "sportsbook")
        text = render({"modules":[dict(id=f, warnings=[]) for f in feeds]}, {f:{} for f in feeds})
        self.assertEqual(text.count("unknown"), 38)

    def test_description_and_observation_are_separate(self):
        coverage = runpy.run_path(str(DOCS / "verify_queues.py"))["coverage"]
        seen = []
        def read(table, query):
            self.assertEqual(table,"team_jobs")
            self.assertEqual(query["select"],"id")
            self.assertEqual(query["is_active"],"eq.true")
            seen.append(query.get("or",""))
            return (6,4,5)[len(seen)-1], []
        counts = coverage(dict(jobs_table="team_jobs"), NOW, read)
        self.assertEqual(counts,dict(active=6,blank=4,unconfirmed_24h=5))
        self.assertIn("description.is.null",seen[1])
        self.assertIn((NOW-timedelta(days=1)).isoformat(),seen[2])

    def test_provider_error_receipt_contains_terminal_cause(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from jobradar.fetch_worker import fetch_provider
        from jobradar.providers.workday import WorkdayProvider
        response = SimpleNamespace(returncode=1,stderr="Traceback"+"x"*3000+"\nWorkdayChallenge: HTTP 429")
        with patch("jobradar.fetch_worker.subprocess.run",return_value=response):
            with self.assertRaisesRegex(RuntimeError, "failed: WorkdayChallenge: HTTP 429"):
                fetch_provider(WorkdayProvider("autostore"),"test")

    def test_retention_counts_are_separate_and_missing_is_unknown(self):
        retention = runpy.run_path(str(DOCS / "verify_queues.py"))["retention"]
        def fetch(table, params, limit):
            self.assertEqual((table, limit), ("job_system_log", 100))
            self.assertEqual(params["source"], "eq.robotics")
            self.assertIn("robotics_jobs_closed_unseen", params["select"])
            return 2, [{"unseen":"503"}, {"unseen":"0"}]
        self.assertEqual(retention("robotics", NOW, fetch), dict(receipts=2,closed_unseen_24h=503))
        for missing in [(0, []), (101, [{"unseen":"1"}]), (1, [{"unseen":None}])]:
            with self.assertRaises(ValueError):
                retention("tech", NOW, lambda *args: missing)


class PublicationEvidence(unittest.TestCase):
    def test_cannot_mix_two_provider_runs_with_distinct_names(self):
        probe = runpy.run_path(str(DOCS / "verify_queues.py"))["source_window"]
        cfg = dict(id="sportsbook", expected_sources=2, runs_table="job_scrape_runs")
        one = dict(provider="a", run_id="x", job_count=1, status="success", started_at=NOW.isoformat())
        def warnings(items):
            return probe(cfg, NOW, lambda *args:(len(items),items))["warnings"]
        self.assertFalse(warnings([one, dict(one, provider="b")]))
        for rows in [[one, dict(one, provider="b",run_id="y")], [one,dict(one, provider="b",run_id=None)],
                     [one,dict(one,provider="b"),dict(one,provider="c")], [one,dict(one,provider="  A ")]]:
            self.assertTrue(warnings(rows))

    def test_published_observation_is_not_workflow_completion(self):
        probe=runpy.run_path(str(DOCS / "verify_queues.py"))["published_observation"]
        cfg=dict(jobs_table="team_jobs")
        self.assertIsNone(probe(cfg,NOW,lambda *a:(0,[])))
        def sample(timestamp):
            return probe(cfg,NOW,lambda *a:(1,[{"last_seen_at":timestamp.isoformat()}]))
        self.assertEqual(sample(NOW),NOW.isoformat())
        with self.assertRaises(ValueError):
            sample(NOW+timedelta(days=1))
