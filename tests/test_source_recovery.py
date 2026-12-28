"""Hosted fixtures, no live employers or Discord."""
import os
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import requests
from jobradar.host_policy import HostDeferred, TeamworkGate
from jobradar import workday_cooldown as cd, workday_http as wd
from tools.record_evidence import preflight_hosts
from runtime.verification.browser_full_collection import refused


def reply(code, **headers):
    res = requests.Response()
    res.status_code = code
    res.headers.update(headers)
    res._content = b"{}"
    res._content_consumed = True
    return res


class Recovery(unittest.TestCase):
    @patch("jobradar.host_policy.sleep")
    def test_cross_stage_concurrency(self, sleep):
        gate = TeamworkGate()
        host = "https://www.teamworkonline.com/"
        send = Mock(return_value=reply(403))
        gate.request(host + "a", "verification", send)
        with self.assertRaises(HostDeferred):
            gate.request(host + "a?duplicate", "listing", send)
        def read(name):
            try:
                gate.request(host + name, "listing", send)
            except HostDeferred:
                return "deferred"
        with ThreadPoolExecutor(3) as pool:
            self.assertEqual(list(pool.map(read, "bcd")).count("deferred"), 2)
        with self.assertRaises(HostDeferred):
            gate.request(host + "e/123", "detail", send)
        self.assertEqual(send.call_count, 2)
        self.assertEqual(gate.request("https://another.example", "listing", lambda: 123), 123)

    def test_single_rate_limit_stops_siblings(self):
        gate = TeamworkGate()
        gate.request("https://www.teamworkonline.com/a", "listing", lambda: reply(429))
        with self.assertRaises(HostDeferred):
            gate.request("https://www.teamworkonline.com/b", "detail", self.fail)

    def test_deadline_replay_and_legacy_rows(self):
        now = time.time()
        host = "team.wd1.myworkdayjobs.com"
        for reason in ["HTTP 429", "HTTP 403", "access_refused", "access_challenge"]:
            row = dict(host=host, retry_not_before=datetime.fromtimestamp(now-1, timezone.utc).isoformat(), reason=reason)
            self.assertEqual(preflight_hosts([row], now)["native"], [host])
        item = {}
        refused(item, "listing", 429, "7200", offset=20)
        until = item["retry_not_before"]
        self.assertEqual(item["listing_offset"], 20)
        self.assertEqual(item["listing_status"], 429)
        self.assertEqual(until - item["refused_at"], 7200)
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, JOBRADAR_RETRY_DIR=d):
            for _ in range(2):
                cd.record(host, "7200", "access_refused", until=until)
            self.assertEqual(cd.retry_at(host), until)

    def test_durable_challenge_precedes_rate_limit(self):
        host = "challenge.wd5.myworkdayjobs.com"
        url = "https://" + host + "/wday/cxs/challenge/site/jobs"
        self.addCleanup(wd._HOSTS.pop, host, None)
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, JOBRADAR_RETRY_DIR=d):
            send = Mock(return_value=reply(403, **{"CF-Mitigated": "challenge"}))
            client = wd.WorkdayHTTP(send, source="fixture", logger=lambda event: None)
            with self.assertRaises(wd.WorkdayChallenge):
                client.request("POST", url)
            self.assertGreater(cd.retry_at(host) - time.time(), 86390)
            with self.assertRaises(wd.WorkdayDeferred):
                client.request("POST", url)
            send.assert_called_once()
