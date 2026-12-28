import gzip
import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import requests
from runtime.verification.browser_full_collection import selection
from runtime.workday.employer_bridge import board_key
from runtime.workday.freshness import evaluate, main
from runtime.workday.preload_workday import compose, load_catalog, valid_listing

NOW = datetime(2026, 12, 16, 18, tzinfo=timezone.utc)
CAT = load_catalog()
ROBOT = [r for r in CAT if r["module"] == "robotics"]
HAWKS = next(r for r in CAT if r["tenant"] == "hawks")
CUBS = [r for r in CAT if r["tenant"] == "my1060wd"]


def inventory(rows, seconds=0):
    at = (NOW - timedelta(seconds=seconds)).isoformat()
    return dict(schema=1, observed_at=at,
                boards={board_key(r): dict(total=0, jobs=[], observed_at=at) for r in rows},
                missing_sources=[r["id"] for r in CAT if r not in rows])


def asset(data, i):
    stamp = int(datetime.fromisoformat(data["observed_at"]).timestamp())
    body = gzip.compress(json.dumps(data).encode())
    return dict(name=f"listings-{stamp}-{i}.json.gz", id=i, size=len(body),
                digest="sha256:"+hashlib.sha256(body).hexdigest(), body=body)


class Decisions(unittest.TestCase):
    def test_single_hawks_file_cannot_block_other_employers(self):
        data = inventory([HAWKS])
        teams = evaluate(CAT, data, "sports_teams", "60", NOW)
        self.assertEqual(len(teams), 13)
        self.assertEqual([k for k,v in teams.items() if v == "fresh"], [HAWKS["id"]])
        robotics = evaluate(CAT, data, "robotics", "150", NOW)
        self.assertEqual(list(robotics.values()), ["missing"]*3)

    def test_club_preflight_never_spends_a_sportsbook_host_request(self):
        wanted = {r["id"] for r in CAT if r["module"] == "sports_teams"}
        for bundle in (None, inventory(CAT)):
            self.assertEqual(set(evaluate(CAT, bundle, "sports_teams", "0", NOW)), wanted)
        sportsbook = set(evaluate(CAT, None, "sportsbook", "60", NOW))
        self.assertEqual(len(sportsbook), 3)
        self.assertFalse(wanted & sportsbook)
        with tempfile.TemporaryDirectory() as d:
            output = Path(d)/"out"
            with patch.dict(os.environ, WORKDAY_SCOPE="sports_teams", MAX_MINUTES="60",
                            GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(Path(d)/"report")), \
                    patch("runtime.workday.freshness.read_bundle",return_value=None), \
                    patch("jobradar.workday_cooldown.retry_at",return_value="held"):
                main()
            self.assertEqual(output.read_text().splitlines(), ["stale=false","sources="])

    def test_expired_refusal_skips_optional_reads_and_active_hold_wins(self):
        from tools.record_evidence import preflight_hosts
        t = NOW.timestamp()
        def entry(host, after, why="access_refused"):
            return dict(host=host, reason=why, retry_not_before=datetime.fromtimestamp(t+after,timezone.utc).isoformat())
        a,b,c = [r["host"] for r in ROBOT]
        plan = preflight_hosts([entry(a, 30), entry(b,-30),entry(c,-86401)], t)
        self.assertEqual(plan, dict(held=[a], native=[b]))
        self.assertEqual(preflight_hosts([entry(a,-60,"access_challenge")], t)["native"], [a])
        self.assertEqual(preflight_hosts([entry(a,1,"access_challenge")], t), dict(held=[a],native=[]))
        self.assertEqual(preflight_hosts([entry(a,-86401,"access_challenge")], t), dict(held=[],native=[]))
        with tempfile.TemporaryDirectory() as d:
            for minutes, allowed in [("150",[c]),("0",[b,c])]:
                output=Path(d)/minutes
                with patch.dict(os.environ, WORKDAY_SCOPE="robotics", MAX_MINUTES=minutes,
                                WORKDAY_PREFLIGHT_HOSTS=json.dumps(plan), GITHUB_OUTPUT=str(output),
                                GITHUB_STEP_SUMMARY=str(Path(d)/"summary")), \
                        patch("runtime.workday.freshness.read_bundle",return_value=None):
                    main()
                self.assertEqual(output.read_text().splitlines(),["stale=true","sources="+",".join(
                    r["id"] for r in ROBOT if r["host"] in allowed)])

    def test_complementary_releases_newest_valid_observation_wins(self):
        late = inventory(CAT, 30)
        key = board_key(ROBOT[0])
        late["boards"][key]["observed_at"] = (NOW-timedelta(minutes=160)).isoformat()
        middle = inventory([ROBOT[0]], 45)
        middle["boards"][key]["total"] = 5
        early = inventory([ROBOT[0]], 60)
        bundle = compose([asset(late,1), asset(middle,2), asset(early,3)],lambda a:a["body"],NOW,CAT)
        self.assertEqual(bundle["boards"][key], early["boards"][key])
        self.assertEqual(set(evaluate(CAT,bundle,"robotics","150",NOW).values()), {"fresh"})

    def test_stale_per_site_including_shared_host_and_zero(self):
        data = inventory(CAT)
        for r, age in zip(CUBS, [3600, 3601, 10801, -61]):
            data["boards"][board_key(r)]["observed_at"] = (NOW-timedelta(seconds=age)).isoformat()
        decisions = evaluate(CAT,data,"sports_teams","60",NOW)
        self.assertEqual([decisions[r["id"]] for r in CUBS], ["fresh","refresh","invalid","invalid"])
        self.assertEqual(set(evaluate(CAT,inventory(ROBOT),"robotics","0",NOW).values()),{"refresh"})
        for value in ("", "-1", "181", "1+1"):
            with self.assertRaises(ValueError):
                evaluate(CAT, data, "robotics", value, NOW)

    def test_invalid_listings_cannot_satisfy_freshness(self):
        row = dict(title="Work", externalPath="/job/Test")
        for bad in [dict(total=True,jobs=[row]), dict(total=2,jobs=[row,row]),
                    dict(total=0,jobs=[],complete=False), dict(total=0,jobs=[],next_cursor="x"),
                    dict(total=1,jobs=[dict(row,externalPath="/job/%2e%2e/x")]),
                    dict(total=1,jobs=[dict(row,title=" ")]),dict(total=1,jobs=[])]:
            self.assertFalse(valid_listing(bad))

    def test_catalog_scope_and_browser_ids(self):
        self.assertEqual(CAT, json.loads(Path("runtime/verification/full-browser-catalog.json").read_text()))
        self.assertEqual(len(selection(CAT,"")),19)
        self.assertEqual(selection(CAT, CUBS[1]["id"]),{CUBS[1]["id"]})
        with self.assertRaises(ValueError):
            selection(CAT, "https://unregistered.example")

    def test_unavailable_release_requests_scoped_refresh(self):
        with tempfile.TemporaryDirectory() as d:
            output = Path(d)/"out"
            with patch.dict(os.environ, WORKDAY_SCOPE="robotics", MAX_MINUTES="150",
                            GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(Path(d)/"report")), \
                    patch("runtime.workday.freshness.read_bundle",side_effect=requests.Timeout):
                main()
            self.assertEqual(output.read_text().splitlines(),["stale=true","sources="+",".join(r["id"] for r in ROBOT)])

    def test_read_only_audit_uses_each_observation_and_preserves_true_zero(self):
        from runtime.workday.freshness import audit
        from contextlib import chdir
        data = inventory([HAWKS])
        with tempfile.TemporaryDirectory() as d, chdir(d), patch.dict(os.environ,GITHUB_STEP_SUMMARY="summary"), \
                patch("runtime.workday.freshness.read_bundle",return_value=data), \
                patch("runtime.workday.freshness.datetime",wraps=datetime) as clock:
            clock.now.return_value = NOW
            audit()
            rows = json.loads(Path("workday-freshness.json").read_text())["boards"]
            self.assertEqual(len(rows),19)
            self.assertEqual([r["count"] for r in rows if r["state"]=="fresh"],[0])
            self.assertEqual(sum(r["count"] is None for r in rows),18)
