import unittest
from pathlib import Path
from runtime.verification.browser_full_collection import deferred_hosts

class HostDeadlines(unittest.TestCase):
    def test_expiry_scope_and_failure(self):
        catalog=[{'host':'a.example'},{'host':'b.example'}]
        self.assertEqual(deferred_hosts('{"a.example":11,"b.example":10}',catalog,10),{'a.example'})
        for raw in ('[]','{"evil.example":12}','{"a.example":"later"}','{"a.example":NaN}'):
            with self.assertRaises(ValueError):
                deferred_hosts(raw,catalog,10)

    def test_browser_step_has_no_private_keys(self):
        flow=(Path(__file__).resolve().parents[1]/'.github/workflows/workday-careers.yml').read_text()
        body=flow.split('\n  collect:',1)[1].split('\n  save-deadlines:',1)[0]
        self.assertIn('needs: deadlines',body)
        self.assertIn('WORKDAY_HOST_DEADLINES:',body)
        self.assertNotIn('secrets.',body)
