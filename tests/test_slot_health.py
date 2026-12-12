from datetime import datetime, timezone
from pathlib import Path
import runpy, unittest

check = runpy.run_path(str(Path(__file__).resolve().parents[1]/"docs/job-scrapers/verify_scrapers.py"))["slot_warnings"]


class Cadence(unittest.TestCase):
    def test_two_daily_slots_at_midnight_with_grace(self):
        when = datetime(2026, 12, 11, 0, 29, tzinfo=timezone.utc)
        runs = [dict(display_title=f"job-radar 2026-12-10T{h}:09:00.000Z", conclusion="success")
                for h in ("00", "12")]
        config = dict(hours_utc=[0, 12], minute_utc=9)
        self.assertEqual(check(config, runs, when), [])
        self.assertIn("missing_slot", check(config, runs, when.replace(minute=40))[0])
        runs[1]["conclusion"] = "failure"
        self.assertIn("unhealthy_slot", check(config, runs, when)[0])

    def test_sender_cannot_use_collection_receipts(self):
        when = datetime(2026,12,12,8,0,tzinfo=timezone.utc)
        cfg = dict(hours_utc=[11,23],minute_utc=0,run_name_prefix="sportsbook-deliver")
        runs = [dict(display_title=f"sportsbook-scrape 2026-12-11T{h}:00:00.000Z",conclusion="success") for h in (23,11)]
        self.assertEqual(len(check(cfg,runs,when)),2)
        for run in runs:
            run["display_title"]=run["display_title"].replace("scrape","deliver")
        self.assertEqual(check(cfg,runs,when),[])
