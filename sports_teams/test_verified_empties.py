import unittest
from unittest.mock import patch, Mock
import live_refresh as live
from providers import ultipro, official_ats
from providers.base import listing_count, ConfirmedEmpty

class TestVerifiedEmpty(unittest.TestCase):
    def test_counts(self):
        for v in [None, False, True, '', -1, 0.0, 0.9, '0.5', 'N/A', [], {}]:
            with self.assertRaises(ValueError):
                listing_count(v)
        for v in [0, '0']:
            self.assertEqual(listing_count(v), 0)

    def test_ukg(self):
        client = Mock()
        result = client.post.return_value.json
        def fetch():
            return ultipro.scrape('NBA','Team','comp','board',session=client)
        for bad in [False, None, 0.2, 1]:
            result.return_value = {'totalCount':bad,'opportunities':[]}
            with self.assertRaises(ValueError):
                fetch()
        result.return_value = {'totalCount':0,'opportunities':[]}
        self.assertIsInstance(fetch(),ConfirmedEmpty)
        result.return_value = {'totalCount':1,'opportunities':[{'Title':'Crew'}]}
        with self.assertRaises(ValueError):
            fetch()
        result.side_effect = [{'totalCount':2,'opportunities':[{'Title':'Crew','Id':'a'}]},
                              {'totalCount':1,'opportunities':[{'Title':'Coach','Id':'b'}]}]
        with self.assertRaises(ValueError):
            fetch()

    def test_plain_empty_is_never_proof(self):
        source = dict(kind='tnse',key='official:tnse',url='https://www.tnse.com/join-our-team/')
        with patch.object(live,'BoundedSession') as session:
            with patch.dict(official_ats.SCRAPERS,{'tnse':lambda *_:[]}):
                self.assertEqual(live.fetch_source(source)['status'],'empty_unverified')
            page = session.return_value.__enter__.return_value.get.return_value
            page.text = 'There are no opportunities available at this time.'
            receipt = live.fetch_source(source)
            self.assertEqual(receipt['status'], 'success', receipt)
            self.assertTrue(receipt['confirmed_empty'])
            page.text += '<a href="/jobs/new">New role</a>'
            self.assertNotEqual(live.fetch_source(source)['status'], 'success')

    def test_teamwork_requires_owned_unfiltered_empty(self):
        from providers import teamwork as tw
        org=tw.TeamWorkOrg('NHL','Anaheim Ducks','sample','')
        page='<h1>Anaheim Ducks Hockey Club</h1><p>No job results for your search.</p>'
        with patch.object(tw,'pages',return_value=[page]):
            self.assertIsInstance(tw.scrape_org(org),ConfirmedEmpty)
        for pages in [[page.replace('Anaheim','Other')],[page,page],['<h1>Anaheim Ducks</h1>'],
                      [page+'<a href="/jobs/1">Role</a>'],[page+'<option selected value="Scouting">Scouting</option>']]:
            with patch.object(tw,'pages',return_value=pages):
                self.assertNotIsInstance(tw.scrape_org(org),ConfirmedEmpty)

    def test_explicit_current_empty(self):
        page=Mock()
        page.text='There are currently no opportunities available at this time.'
        client=Mock()
        client.get.return_value=page
        self.assertIsInstance(official_ats.tnse({'url':'https://www.tnse.com/join-our-team/'},client),ConfirmedEmpty)
