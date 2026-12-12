import gzip
import hashlib
import runpy
import unittest
from pathlib import Path
from unittest.mock import patch


class SnapshotIntegrity(unittest.TestCase):
    def test_public_fallback_also_requires_matching_digest_and_size(self):
        for rel in ("jobradar/workday_snapshot.py", "sportsbook/scripts/lib/workday_snapshot.py"):
            reader = runpy.run_path(str(Path(__file__).resolve().parents[1] / rel))
            data = gzip.compress(b'{"test":1}')
            asset = dict(name="listings-1-2.json.gz", state="uploaded", size=len(data))
            with patch("requests.Session") as session:
                response = session.return_value.__enter__.return_value.get.return_value
                response.json.return_value = {"assets":[asset]}
                response.iter_content.return_value = [data]
                with self.assertRaises(ValueError):
                    reader["_fetch"](None)
                asset["digest"] = "sha256:" + hashlib.sha256(data).hexdigest()
                self.assertEqual(reader["_fetch"](None), {"test":1})
                asset["size"] += 1
                with self.assertRaises(ValueError):
                    reader["_fetch"](None)
