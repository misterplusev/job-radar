from unittest import TestCase
from unittest.mock import Mock, patch
from providers.wynn import description, WynnProvider

ITEM = dict(id="123",uuid="abc",name="Analyst",releasedDate="2026-12-12")
DETAIL = dict(ITEM,jobAd=dict(sections=dict(jobDescription=dict(text="<p>First</p>"),
                                          qualifications=dict(text="<b>Second</b>"))))


class Ads(TestCase):
    def test_verify_identity_and_read_real_ad(self):
        self.assertEqual(description(ITEM,DETAIL).split(),["First","Second"])
        for changes in (dict(active=False),dict(id="456"),dict(name="Other"),dict(uuid="xyz"),dict(jobAd={})):
            with self.assertRaises(ValueError):
                description(ITEM,dict(DETAIL,**changes))

    def test_malformed_cannot_close(self):
        client=Mock()
        for page in (dict(content=[]),dict(offset=0,totalFound=2,content=[ITEM,ITEM]),
                     dict(offset=0,totalFound=1,content=[])):
            client.get.return_value.json.return_value=page
            with self.assertRaises(ValueError):
                WynnProvider().collect(client)

    def test_no_metadata_substitution(self):
        client=Mock()
        client.get.return_value.json.side_effect=[dict(offset=0,totalFound=1,content=[ITEM]),dict(DETAIL,id="wrong")]
        client.get.return_value.status_code=200
        with patch("providers.wynn.is_corporate_role",return_value=True):
            row,=WynnProvider().collect(client)
        self.assertTrue(row.detail_unavailable)
        self.assertEqual(row.description,"")
