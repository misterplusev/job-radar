import unittest
from unittest.mock import patch
from live_refresh import TeamworkGate, fetch_source, may_close


class SharedGateTests(unittest.TestCase):
    def test_deferred_board_is_never_empty_or_closable(self):
        gate = TeamworkGate()
        gate.stop = dict(cause_http=429, host="www.teamworkonline.com")
        with patch("requests.Session.request") as send:
            result = fetch_source(dict(kind="teamworkonline", key="tw:demo", path="demo",
                                       league="NBA", team="Fixture"), gate=gate)
        send.assert_not_called()
        self.assertEqual(result["status"], "error")
        self.assertFalse(result["transport"]["attempted"])
        self.assertFalse(result["confirmed_empty"])
        self.assertFalse(may_close(result))
