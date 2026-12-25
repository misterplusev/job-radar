import json
from unittest import TestCase
from unittest.mock import Mock, patch

from jobradar.providers import impulse_dates as dates
from jobradar.providers.pinpoint import PinpointProvider

U = 'https://impulsespace.pinpointhq.com/en/postings/9fc85d8f-ac39-4d27-80b4-ee848b15966e'
D = '2024-04-17T00:30:00+01:00'
UTC = '2024-04-16T23:30:00+00:00'


def html(**fields):
    return '<script type="application/ld+json">' + json.dumps({'@graph': [
        {'@type': 'JobPosting', 'datePosted': D, 'url': U, **fields}]}) + '</script>'


class PublicDates(TestCase):
    def test_only_unambiguous_posting_dates(self):
        self.assertEqual(dates.posted(html(), U), UTC)
        for markup in [html(datePosted=None, dateModified=D), html(url=U[:-1]+'c'),
                       html(datePosted='2999-12-01T00:00:00Z'),html(datePosted='today'),
                       html()+html(datePosted='2024-01-01T00:00:00Z')]:
            self.assertIsNone(dates.posted(markup, U))
        self.assertIsNone(dates.posted(html(), 'https://example.org'))

    @patch('jobradar.providers.impulse_dates.time.sleep')
    @patch('jobradar.providers.impulse_dates.requests.Session')
    def test_refusal_and_redirect_stop_detail_reads(self, session, sleep):
        get = session.return_value.__enter__.return_value.get
        for code in (301, 403, 429, 503):
            get.reset_mock()
            get.return_value.status_code = code
            self.assertEqual(dates.enrich([U, U[:-1]+'d']), {})
            self.assertEqual(get.call_count, 1)
            self.assertFalse(get.call_args.kwargs['allow_redirects'])

    @patch('jobradar.providers.pinpoint.CACHE')
    @patch('jobradar.providers.pinpoint.known', return_value={U: UTC})
    @patch('jobradar.providers.pinpoint.enrich', return_value={})
    @patch('jobradar.providers.pinpoint.http_get')
    def test_cache_reused_and_inventory_still_corporate(self, get, enrich, known, cache):
        get.side_effect=[Mock(content=f'<h2>1 open position</h2><a href="{U}">Role</a>'.encode()),
                         Mock(**{'json.return_value': {'data': [{'url':U,'deadline_at':D}]}})]
        row, = PinpointProvider('impulsespace').fetch('fixture')
        self.assertEqual((row.url,row.posted_at),(U,UTC))
        enrich.assert_called_once_with([])
