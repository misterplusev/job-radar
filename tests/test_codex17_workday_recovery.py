import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import unittest
from runtime.workday.employer_bridge import TARGETS, augment, board_key


class EmployerFallback(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 13, tzinfo=timezone.utc)
        self.catalog = json.loads((Path(__file__).parents[1] / "runtime/workday/catalog.json").read_text())
        self.sources = [r for r in self.catalog if r["id"] in TARGETS]
        self.feeds = {s["id"]:dict(source=s["id"], observed_at=self.now.isoformat(), complete=True,
            total=1, closure_authority=True, next_cursor=None, authorization_ref="test-only",
            jobs=[dict(title="Test fixture", requisition_id="TEST1",
                       url=f'https://{s["host"]}/{s["site"]}/job/TEST1')]) for s in self.sources}

    def test_catalog(self):
        self.assertEqual(len(self.sources), 14)
        bundle, report = augment(None, self.feeds, self.catalog, self.now)
        self.assertEqual(set(report.values()), {"employer_verified"})
        self.assertEqual(len(bundle["boards"]), 14)
        for b in bundle["boards"].values():
            self.assertEqual(b["jobs"][0]["externalPath"], "/job/TEST1")

    def test_cross_site_or_invalid_rows_fail_only_that_site(self):
        s = self.sources[0]
        for path in ("/other/job/X", "/%2e%2e/job/X", "/site/job/x?redirect=1"):
            self.feeds[s["id"]]["jobs"][0]["url"] = "https://"+s["host"]+path
            bundle, report = augment(None, self.feeds, self.catalog, self.now)
            self.assertEqual(report[s["id"]], "rejected")
            self.assertEqual(len(bundle["boards"]), 13)

    def test_never_overwrite_primary_or_restamp_it(self):
        source = self.sources[1]
        key = board_key(source)
        original = {"observed_at":(self.now-timedelta(hours=1)).isoformat(), "total":0, "jobs":[]}
        new, report = augment({"boards":{key:original}}, self.feeds, self.catalog, self.now)
        self.assertEqual(report[source["id"]], "primary")
        self.assertEqual(new["boards"][key], original)

    def test_no_empty_partial_stale_or_duplicate_recovery(self):
        for patch in (dict(total=0,jobs=[]), dict(complete=False), dict(next_cursor="page2"),
                      dict(closure_authority=False), dict(total=12), dict(authorization_ref=""),
                      dict(observed_at=(self.now-timedelta(hours=4)).isoformat())):
            bundle, _ = augment(None,{k:{**v,**patch} for k,v in self.feeds.items()},self.catalog,self.now)
            self.assertIsNone(bundle)
        bundle, _ = augment(None,{k:{**v,"jobs":v["jobs"]*2,"total":2}
                                  for k,v in self.feeds.items()},self.catalog,self.now)
        self.assertIsNone(bundle)

    def test_preserve_configured_locale_but_never_cross_boards(self):
        for row in self.sources:
            self.feeds[row["id"]]["jobs"][0]["url"] = row["url"]+"/job/TEST1"
        bundle, _ = augment(None, self.feeds, self.catalog, self.now)
        self.assertEqual(len(bundle["boards"]),14)
        self.assertEqual({v["jobs"][0]["externalPath"] for v in bundle["boards"].values()},{"/job/TEST1"})
        for row in self.sources:
            self.feeds[row["id"]]["jobs"][0]["url"] = row["url"]+"/job/%2e%2e/team"
        bad, _ = augment(None, self.feeds, self.catalog, self.now)
        self.assertIsNone(bad)
