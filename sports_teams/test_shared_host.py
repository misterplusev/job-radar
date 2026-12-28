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

    def test_single_portal_does_not_consume_employer_request(self):
        from jobradar import employer
        portal="https://www.teamworkonline.com/basketball-jobs/demo"
        club="https://example.org/careers"
        rows={"tw:demo": {(portal,portal)}, "tw:other": {(club, portal)}}
        with patch.object(employer,"routes",return_value=rows), \
             patch("requests.Session.get") as get, patch("jobradar.employer.time.sleep"):
            get.return_value.__enter__.return_value.status_code=403
            get.return_value.__enter__.return_value.is_redirect=False
            obs=employer.observe("teams",gate=TeamworkGate())
        self.assertEqual([call.args[0] for call in get.call_args_list],[club])
        self.assertEqual(obs["tw:demo"][0][2],"same_as_listing")
        self.assertFalse(employer.verify("tw:demo",obs,[{"url":portal+"/role-1234567"}],True)["closure_authority"])

    def test_soft_challenge_is_one_attempt_then_40_deferrals(self):
        import requests
        gate=TeamworkGate()
        response=requests.Response()
        response.status_code=200
        response.url="https://www.teamworkonline.com/club-0"
        response._content=b"<html><title>Just a moment...</title></html>"
        response._content_consumed=True
        with patch("requests.Session.request",return_value=response) as send:
            results=[fetch_source(dict(kind="teamworkonline",key=f"tw:club-{i}",path=f"club-{i}",
                                       league="NBA",team="Fixture"),gate=gate) for i in range(41)]
        self.assertEqual(send.call_count,1)
        self.assertEqual(results[0]["transport"]["decision"],"challenge")
        self.assertEqual(sum(r["transport"]["attempted"] for r in results),1)
        self.assertTrue(all(r["transport"]["decision"]=="deferred" for r in results[1:]))
        self.assertFalse(any(may_close(r) for r in results))

    def test_registered_bruins_board_cannot_stop_the_teamwork_host(self):
        from jobradar import employer
        keys=employer.routes("teams")
        self.assertEqual(len(keys),152)
        portal="https://careers.delawarenorth.com/bruins-jobs/"
        self.assertEqual(keys["official:bruins"],[(portal,portal)])
        self.assertEqual(sum(k.startswith("tw:") for k in keys),41)
        with patch("requests.Session.get") as get:
            obs=employer.observe("teams",gate=TeamworkGate(),only=["official:bruins"])
        get.assert_not_called()
        self.assertEqual(obs["official:bruins"][0][2],"same_as_listing")
        self.assertFalse(employer.verify("official:bruins",obs,[],True,empty=True)["closure_authority"])
