from unittest import TestCase
from unittest.mock import Mock,patch
from providers import rebet, ballys


class JobText(TestCase):
    def test_only_matched_employer_content(self):
        doc = "<h1>Rebet, Inc. Product Manager</h1><h3>Description</h3><p>"+ "Real duties. "*18 +"</p><h4>Salary</h4>Stop"
        self.assertFalse(rebet.description_from_posting(doc, "Different role"))
        text = rebet.description_from_posting(doc, "Product Manager")
        self.assertIn("Real duties",text)
        self.assertNotIn("Stop",text)

    def test_refused_detail_stops_and_keeps_listings(self):
        fetch = Mock(return_value=(429,"",""))
        jobs = [Mock(url="https://jobs.gusto.com/postings/one",description="") for _ in range(3)]
        self.assertEqual(len(rebet.add_descriptions(jobs,fetch)),3)
        fetch.assert_called_once()
        self.assertTrue(all(j.detail_unavailable for j in jobs))

    def test_ballys_full_description(self):
        with patch.object(ballys, "session") as factory:
            resp = factory.return_value.post.return_value
            hit = {"business_unit":"Corporate","jd_url":"/job/one","title":"Test","description":"<p>Employer text</p>"}
            resp.json.return_value={"hits":[hit],"page":0,"nbPages":1}
            self.assertEqual(ballys.BallysProvider().scrape()[0].description,"Employer text")
            resp.json.return_value={"hits":[],"page":0,"nbPages":2}
            with self.assertRaises(RuntimeError):
                ballys.BallysProvider().scrape()
