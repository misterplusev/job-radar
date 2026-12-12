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
