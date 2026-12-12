import unittest
from providers import PROVIDERS


class IntegrityTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(len(PROVIDERS), 24)
        self.assertEqual(len({p.company for p in PROVIDERS}), 24)

    def test_board(self):
        from providers.rebet import parse_board, SourceBlocked
        a = '<a href="/postings/rebet-inc-analyst-01" class="new"><h3>Risk &amp; Trading</h3></a>'
        page = "<title>Rebet</title>" + a
        self.assertEqual(parse_board(page)[0].title, "Risk & Trading")
        self.assertTrue(parse_board("Rebet has no openings at this time").confirmed_empty)
        with self.assertRaises(SourceBlocked):
            parse_board("Just a moment")
        for invalid in (page + a, page.replace("h3", "div"), page.replace("/postings", "https://other.org/postings"),
                        "Rebet loading", page + '<a rel="next">Next</a>'):
            with self.assertRaises(ValueError):
                parse_board(invalid)

    def test_alias_and_intent(self):
        from scrape import prepare_new, _outbox_payload
        base = "https://careers.draftkings.com/jobs/"
        prior = [{"url": base + "jr123/old/", "first_seen_at": "2026-01-01"}]
        rows = [{"company": "DraftKings", "url": base + s, "source_payload": {}}
                for s in ("jr123/new/", "jr1234/new/")]
        self.assertEqual(prepare_new(rows, prior, {"JR123"}), rows[1:])
        self.assertEqual(rows[0]["source_payload"]["aliases"], [prior[0]["url"]])
        self.assertEqual(rows[0]["posted_at"], "2026-01-01")
        self.assertIsNone(_outbox_payload(rows[1])["posted_at"])
        self.assertEqual(prepare_new(rows, prior, set()), rows)

    def test_receipt(self):
        from provider_runner import run_providers
        from providers.base import ConfirmedEmptyJobs
        from scrape import record_scrape_run
        from unittest.mock import Mock
        source = Mock(company="test")
        source.scrape.return_value = ConfirmedEmptyJobs()
        r = run_providers([source], timeout_seconds=10).receipts[0]
        post = Mock()
        record_scrape_run("https://example.invalid", "", "test", r.status, 0, receipt=r, post=post)
        body = post.call_args.kwargs["json"]
        self.assertLessEqual(body["started_at"], body["finished_at"])
        self.assertEqual(body["metadata"]["duration_ms"], r.duration_ms)

    def test_detail_refusal_does_not_invalidate_a_verified_listing(self):
        from lib.complete_listings import read_detail, full_listings
        from lib.workday_http import WorkdayDeferred
        from unittest.mock import Mock
        client = Mock()
        client.request.side_effect = WorkdayDeferred("HTTP 303")
        self.assertIsNone(read_detail(client, "https://example.invalid/job/12"))
        with self.assertRaises(WorkdayDeferred):
            full_listings(client, "https://example.invalid/jobs", 20)
