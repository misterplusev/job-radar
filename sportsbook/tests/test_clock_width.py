import unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from lib.iso_time import read_timestamp


class TimeWidths(unittest.TestCase):
    def test_widths(self):
        root=Path(__file__).resolve().parents[2]
        self.assertEqual((root/"jobradar/iso_time.py").read_bytes(),(root/"sportsbook/scripts/lib/iso_time.py").read_bytes())
        self.assertEqual(read_timestamp("2026-12-25T11:26:03.32741+00:00").microsecond,327410)
    def test_publication_bounds(self):
        from scrape import _is_recently_posted
        now=datetime.now(timezone.utc)
        self.assertFalse(_is_recently_posted((now+timedelta(days=1)).isoformat()))
        self.assertTrue(_is_recently_posted((now-timedelta(hours=1)).isoformat().replace("+00:00","Z")))
