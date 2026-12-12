from unittest import TestCase
from unittest.mock import patch
from jobradar.fill_text import prepared, batches, plan
from jobradar.models import Job


class MissingText(TestCase):
    def test_identity_and_authority(self):
        row = dict(id=2,company="X",url="https://example.org/12",title="Test",ats="greenhouse",slug="x",old_hash=None)
        job = Job(company="X",url=row["url"],title="Test",source="greenhouse",provider_slug="x",description="Example."*100)
        self.assertEqual(prepared(row, job)["body"], job.description)
        for field in ("company", "title","url","slug","ats"):
            self.assertIsNone(prepared(dict(row, **{field:"Other"}), job))
        with patch("jobradar.fill_text.fetch_provider",return_value=[job]):
            self.assertEqual(len(plan([row],{("greenhouse","x"):object()})[0]),1)
        job.description=""
        self.assertIsNone(prepared(row,job))

    def test_enforced_budget_and_distinct_rows(self):
        self.assertEqual([len(b) for b in batches([{"id":i} for i in range(76)])], [75,1])
        with self.assertRaises(ValueError):
            list(batches([{"id":1}]*2))
        with self.assertRaises(ValueError):
            list(batches([{"id":i} for i in range(1501)]))
