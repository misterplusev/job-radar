import contextlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import requests

import run
from jobradar import publish
from jobradar.robotics_alerts import notify_partial, published_partial


def snapshot(errors, size=60):
    providers = [dict(provider=f"source:{n}", status="error" if n in errors else "success",
                      complete=n not in errors) for n in range(size)]
    return dict(module="robotics", status="degraded", providers=providers, expected_providers=size,
                publish={"upserted": 13971, "delivered": 0})


def history(errors, size=60):
    return [dict(source=f"source:{n}", run_id="100.1", collection="error" if n in errors else "success")
            for n in range(size)]


class RoboticsAlerts(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(publish, "DISCORD_WEBHOOK_JOBS", "https://example.invalid/jobs"))
        self.post = self.enterContext(patch("requests.post", return_value=Mock(status_code=204)))
        self.read = self.enterContext(patch.object(publish, "_get", return_value=Mock(status_code=200)))

    def test_58_of_60_still_degraded_without_repeat(self):
        self.read.return_value.json.return_value = list(reversed(history({2, 5})))
        m = snapshot({2, 5})
        self.assertEqual(notify_partial(m, "https://example.invalid", "fixture"), "unchanged")
        self.assertEqual(m["status"], "degraded")
        self.assertEqual(self.read.call_args.kwargs["params"]["feed"], "eq.robotics")
        self.post.assert_not_called()

    def test_equal_counts_different_sources_no_pings_and_no_raw_errors(self):
        self.read.return_value.json.return_value = history({2, 4})
        m = snapshot({2, 5})
        m["providers"][5]["error"] = "private detail @everyone"
        self.assertEqual(notify_partial(m, "https://example.invalid", "fixture"), "changed")
        self.assertEqual(self.post.call_count, 1)
        payload = self.post.call_args.kwargs["json"]
        self.assertEqual(payload["allowed_mentions"], {"parse": []})
        self.assertNotIn("content", payload)
        self.assertNotIn("private detail", str(payload))
        self.assertNotIn("@here", str(payload))
        self.assertIn("58 of 60", str(payload))
        self.assertIn("source:5", str(payload))

    def test_incomplete_or_mixed_history_never_emits_an_outage(self):
        rows = history({2, 5})
        for bad in [rows[:-1], [dict(rows[0], run_id="99.1")] + rows[1:], rows[1:]+[rows[1]]]:
            self.read.return_value.json.return_value = bad
            self.assertEqual(notify_partial(snapshot({2, 5}), "url", "fixture"), "history_incomplete")
        self.read.side_effect = requests.Timeout
        self.assertEqual(notify_partial(snapshot({2, 5}), "url", "fixture"), "history_unavailable")
        self.post.assert_not_called()

    def test_no_false_success_for_partial_write_or_insufficient_coverage(self):
        self.assertTrue(published_partial(snapshot({2}, 4)))
        self.assertFalse(published_partial(snapshot({2, 3}, 4)))
        m = snapshot({2, 5})
        for patch_data in [{"expected_providers": 61}, {"module": "tech"}, {"status":"failed"},
                           {"publish":{}}, {"publish":{"upserted":300}},
                           {"publish":{"upserted":4, "delivered":0, "error":"failed"}}]:
            self.assertFalse(published_partial({**m, **patch_data}))
        m["providers"][0]["telemetry_error"] = "Timeout"
        self.assertFalse(published_partial(m))

    def test_ingest_and_real_failure_dispatch(self):
        self.enterContext(patch.object(run.settings, "SUPABASE_URL", "offline"))
        self.enterContext(patch.object(run.settings, "SUPABASE_SERVICE_ROLE_KEY", "fixture"))
        self.enterContext(patch.object(publish, "supabase_env", return_value=("offline", "fixture")))
        providers = [SimpleNamespace(source="source", provider_slug=str(i)) for i in range(4)]
        self.enterContext(patch.object(run, "build_providers", return_value=providers))
        self.enterContext(patch('jobradar.employer.observe',return_value={}))
        self.enterContext(patch('jobradar.employer.verify', return_value={
            "changed":False, "verified":False, "closure_authority":False}))
        self.enterContext(patch("jobradar.employer.summary", return_value={"held":4}))
        self.enterContext(patch.object(publish, "record_run"))
        fetch = self.enterContext(patch("jobradar.fetch_worker.fetch_provider"))
        writer = self.enterContext(patch.object(publish, "publish",return_value={"upserted":3,"delivered":1}))
        fatal = self.enterContext(patch.object(publish, "notify_failure"))
        self.enterContext(patch.dict("os.environ", {"WORKDAY_MISSING_DETAILS":"0"}))
        self.read.return_value.json.return_value = history({3},4)
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                patch.object(run, "Path", side_effect=lambda value: Path(tmp)/value):
            fetch.side_effect = [[object()]]*3+[RuntimeError("deferred")]
            self.assertEqual(run.cmd_ingest(None),0)
            fatal.assert_not_called()
            self.post.assert_not_called()
            self.assertFalse(writer.call_args.kwargs["allow_deactivate"])
            actual = json.loads((Path(tmp)/"data/runtime/latest_manifest.json").read_text())
            self.assertEqual(actual["status"],"degraded")
            self.assertEqual(actual["coverage_notice"],"unchanged")
            self.assertEqual(actual["publish"]["delivered"],1)
            fetch.side_effect = [[object()]]*2+[RuntimeError("bad")]*2
            self.assertEqual(run.cmd_ingest(None),1)
            self.assertEqual(fatal.call_count,1)
            fetch.side_effect = [[object()]]*4
            writer.side_effect = RuntimeError("publish failed")
            self.assertEqual(run.cmd_ingest(None),1)
            self.assertEqual(fatal.call_count,2)
