from unittest import TestCase
from unittest.mock import Mock
from public_details import fetch, CACHE


class PublicText(TestCase):
    def setUp(self):
        CACHE.clear()
        self.client = Mock()
        self.response = self.client.get.return_value
        self.response.status_code = 200

    def read(self, provider, url):
        return fetch(self.client, dict(platform=provider, url=url, title='Game Lead'), lambda _: {})

    def test_adp_index_then_real_id(self):
        item = dict(clientRequisitionID="78", itemID="abc", requisitionTitle="Game Lead")
        self.response.json.side_effect = [dict(jobRequisitions=[item], meta=dict(totalNumber=1)),
                                          dict(item, requisitionDescription='work'), dict(item, itemID='mismatch')]
        url = 'https://workforcenow.adp.com/x?cid=aa&ccId=cc&jobId=78'
        self.assertEqual(self.read('adp', url), 'work')
        self.assertTrue(self.client.get.call_args.args[0].endswith('/abc'))
        with self.assertRaises(ValueError):
            self.read('adp', url)
        self.assertEqual(self.client.get.call_count, 3)

    def test_html_title_and_region(self):
        self.response.text = '<h1>Game Lead</h1><div id="gnewtonJobDescriptionText">work</div>Ignore'
        self.assertEqual(self.read('paycor','https://recruitingbypaycor.com/job'), 'work')
        self.response.text = self.response.text.replace('Lead','Director')
        with self.assertRaises(ValueError):
            self.read('paycor','https://recruitingbypaycor.com/job')

    def test_tenant_and_id(self):
        with self.assertRaises(ValueError):
            self.read('bamboohr','https://evilbamboohr.com/careers/3')
        self.client.get.assert_not_called()
        self.response.json.return_value = dict(result=dict(jobOpening=dict(
            jobOpeningName='Game Lead', description='full', jobOpeningShareUrl='https://team.bamboohr.com/careers/5')))
        with self.assertRaises(ValueError):
            self.read('bamboohr','https://team.bamboohr.com/careers/3')

    def test_bkse_wrong_id(self):
        with self.assertRaises(ValueError):
            self.read('bkse','https://bkse.com/careers/job/23?gh_jid=24')
        self.client.get.assert_not_called()

    def test_kings_distinct_role_and_location(self):
        from providers.official_ats import aeg_kings
        self.response.url = 'https://aegworldwide.com/careers/job-search'
        self.response.text = ('<a href="/careers/jobs/KINGS1/game-lead"><div>Game Lead</div>'
                              '<div>Sales</div><div>LA</div><div>View Role</div></a>')
        job, = aeg_kings({"url":self.response.url},self.client)
        self.assertEqual((job['title'],job['location']),('Game Lead','LA'))
        self.response.text = '<h1>Game Lead</h1>'
        item = dict(title="Game Lead",description="Sports "*30)
        self.assertEqual(fetch(self.client,dict(job,platform="aeg_kings"),lambda _:item),item["description"])
