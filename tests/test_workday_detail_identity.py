from unittest import TestCase
from unittest.mock import patch
from jobradar.models import Job
from jobradar.workday_details import endpoint,body,enrich
from jobradar.workday_http import WorkdayChallenge


class TextIdentity(TestCase):
    def setUp(self):
        self.job = Job(company="Boston Dynamics",provider_slug="bostondynamics",source="workday",title="Manager",
                       url="https://bostondynamics.wd1.myworkdayjobs.com/Boston_Dynamics/job/Boston/Manager_R1")
        self.info = dict(jobReqId="R1", title="Manager", jobDescription="<p>"+"Details "*35+"</p>")

    def test_detail(self):
        self.assertIn("/wday/cxs/bostondynamics/Boston_Dynamics/job/",endpoint(self.job))
        self.assertNotIn("<p>",body(self.job,dict(jobPostingInfo=self.info)))
        for changes in (dict(title="Other"),dict(jobReqId="R2"),dict(jobDescription="Missing"),dict(canApply=False)):
            with self.assertRaises(ValueError):
                body(self.job,dict(jobPostingInfo=dict(self.info,**changes)))
        self.job.url="https://example.org/job/Manager_R1"
        with self.assertRaises(ValueError):
            endpoint(self.job)

    def test_stop_after_challenge(self):
        with patch("jobradar.workday_details.WorkdayHTTP.request",side_effect=WorkdayChallenge("refusal")) as get:
            stats=enrich([self.job]*3)
        self.assertEqual(get.call_count,1)
        self.assertEqual(stats["bostondynamics"]["accepted"],0)
        self.assertFalse(self.job.description)

    def test_skip_saved_or_unobserved(self):
        from jobradar.workday_details import enrich_observed
        with patch("jobradar.publish._get") as lookup, patch("jobradar.workday_details.WorkdayHTTP.request") as get:
            self.assertFalse(enrich_observed([], "https://example.org", "test"))
            lookup.assert_not_called()
            lookup.return_value.json.return_value = [dict(url=self.job.url)]
            self.assertFalse(enrich_observed([self.job],"https://example.org","test"))
            get.assert_not_called()
