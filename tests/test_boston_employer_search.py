from unittest import TestCase
from unittest.mock import Mock
from types import SimpleNamespace
from jobradar.providers.boston_careers import LINK, collect

PAGES = '<div class="Careers-pagination__mobile">Page 1 of 2</div>'


def job(i):
    return (f'<li><a class="Careers-title" href="{LINK}/job/Office/Lead_R{i}">Lead</a>'
            '<p class="Careers-location">Office</p></li>')


class EmployerSearch(TestCase):
    def read(self, fragments):
        client=Mock()
        client.post.side_effect=[SimpleNamespace(text=f,status_code=200,raise_for_status=lambda:None)
                                 for f in fragments]
        return collect("run",client,lambda _:None)

    def test_corporate_links_keep_source_and_no_guessed_dates(self):
        first="".join(job(i) for i in range(20))
        rows=self.read([PAGES,first,job(21),PAGES,first])
        self.assertEqual(len(rows),21)
        self.assertEqual(rows[0].provider_slug,"bostondynamics")
        self.assertTrue(rows[0].run_id.endswith(":corporate"))
        self.assertFalse(rows[0].description)
        self.assertIsNone(rows[0].posted_at)

    def test_duplicates_missing_and_churn_fail(self):
        first="".join(job(i) for i in range(20))
        for fragment in ([PAGES,job(0)],[PAGES,first,job(1)],[PAGES,first,job(21),PAGES,first.replace("Lead","Other")],
                         [PAGES,first,job(21).replace(LINK,"https://example.com")],
                         [PAGES,first,""],["No jobs"]):
            with self.assertRaises(ValueError):
                self.read(fragment)

    def test_empty_shell_uses_only_checked_board(self):
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from jobradar.providers.workday import WorkdayProvider
        from jobradar.workday_http import WorkdayDeferred
        from jobradar.workday_cooldown import record
        import os, time
        provider=WorkdayProvider("bostondynamics")
        with TemporaryDirectory() as tmp, patch.dict(os.environ, BOSTON_EMPLOYER_SEARCH="1", JOBRADAR_RETRY_DIR=tmp), \
             patch("jobradar.workday_snapshot.board_detail",return_value=None), \
             patch("jobradar.providers.workday.requests.Session") as session, \
             patch("jobradar.providers.workday.requests.post") as send:
            from pathlib import Path
            (Path(tmp)/"previous.json").write_text("[]")
            corp=session.return_value.__enter__.return_value.post
            corp.return_value=SimpleNamespace(text="<html><div></div></html>",status_code=200,raise_for_status=lambda:None)
            with patch("jobradar.providers.workday._fetch_page") as page:
                page.return_value={"total":1,"jobPostings":[{"title":"Lead","externalPath":"/job/Office/Lead_R1"}]}
                rows=provider.fetch("run")
                self.assertEqual(rows[0].run_id,"run:board_only")
                self.assertEqual(rows[0].url,LINK+"/job/Office/Lead_R1")
                self.assertEqual(page.call_args.args[0],"https://bostondynamics.wd1.myworkdayjobs.com/wday/cxs/bostondynamics/Boston_Dynamics/jobs")
                page.return_value={"total":0,"jobPostings":[]}
                with self.assertRaisesRegex(ValueError,"empty Boston"):
                    provider.fetch("run")
                page.reset_mock()
                with patch.dict(os.environ,JOBRADAR_RETRY_DIR=""):
                    with self.assertRaises(ValueError):
                        provider.fetch("run")
                for markup in ["Access denied",PAGES.replace("of 2","of 55"),"<div class='Careers-pagination__mobile'>?</div>"]:
                    corp.return_value.text=markup
                    with self.assertRaises(ValueError):
                        provider.fetch("run")
                page.assert_not_called()
            corp.return_value.text="<html></html>"
            record("bostondynamics.wd1.myworkdayjobs.com",None,"access_challenge",until=time.time()+1000)
            with self.assertRaises(WorkdayDeferred):
                provider.fetch("run")
            send.assert_not_called()
