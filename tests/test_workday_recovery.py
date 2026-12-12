import gzip
import hashlib
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from runtime.workday.preload_workday import compose
from jobradar import workday_snapshot as reader
from jobradar.providers import workday

NOW = datetime.now(timezone.utc).replace(microsecond=0)
CAT = [dict(id=x, host=x, tenant="t", site="s") for x in "ab"]


def asset(minutes, key, total=1):
    at = NOW-timedelta(minutes=minutes)
    jobs = [dict(title="Test",externalPath="/job/X")] if total else []
    data = dict(schema=1, observed_at=at.isoformat(), boards={key+"/t/s":dict(total=total,jobs=jobs)},
                missing_sources=sorted(set("ab")-{key}))
    raw = gzip.compress(json.dumps(data).encode())
    return dict(name=f"listings-{int(at.timestamp())}-1.json.gz",id=minutes,size=len(raw),
                digest="sha256:"+hashlib.sha256(raw).hexdigest(),raw=raw)


class Recovery(unittest.TestCase):
    def test_whole_boards_preserve_observation_and_zero(self):
        data = compose([asset(90,"a"), asset(15,"b"), asset(10,"a",0)], lambda a:a["raw"], NOW,CAT)
        self.assertFalse(data["missing_sources"])
        self.assertEqual(data["boards"]["a/t/s"]["total"],0)
        with patch.dict(os.environ, WORKDAY_LISTINGS_FILE="fixture"), patch.object(reader,"_fetch",return_value=data), \
                patch.object(reader,"_cache",(None,0,None)):
            self.assertEqual(reader.board("b","t","s")[0],(NOW-timedelta(minutes=15)).isoformat())
            data["boards"]["b/t/s"]["observed_at"]=(NOW-timedelta(hours=4)).isoformat()
            self.assertIsNone(reader.board("b","t","s"))

    def test_corrupt_and_expired_ignored(self):
        bad = asset(5,"a")
        bad["digest"] = "bad"
        data = compose([bad,asset(15,"b"),asset(181,"a")], lambda a:a["raw"], NOW,CAT)
        self.assertEqual(data["missing_sources"],["a"])

    def test_incomplete_inventories_never_reconcile(self):
        p = dict(externalPath="/job/A",title="Role")
        q = dict(externalPath="/job/B",title="Role")
        def page(n,*rows):
            return dict(total=n,jobPostings=list(rows))
        for pages in ([page(2,p,p)], [page(2,p),page(1,q)], [page(1,p,q)],
                      [page(1,dict(p,externalPath="https://wrong.example/"))],
                      [page(1,dict(p,externalPath="/job/%2e%2e/other"))]):
            with patch("jobradar.workday_snapshot.board",return_value=None), \
                    patch.object(workday,"_fetch_page",side_effect=pages), self.assertRaises(ValueError):
                workday.WorkdayProvider("bostondynamics").fetch("test")
