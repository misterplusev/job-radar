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
