import unittest
from unittest.mock import patch
import scrape
from providers import PROVIDERS
from providers.base import Job


class EmployerGate(unittest.TestCase):
    def test_all_24_match_registered_names(self):
        self.assertEqual({p.company for p in PROVIDERS}, set(scrape.employer.routes('sportsbook')))

    def test_only_verified_company_can_close_its_rows(self):
        current = [Job(c, 'Open', f'https://example.org/{c}', 'Remote', '', '', '') for c in ('A','B')]
        with (patch.object(scrape, 'sb_required_env', return_value=('test','test')),
              patch.object(scrape, 'fetch_existing_jobs', return_value=[{'url':'https://example.org/old'}]),
              patch.object(scrape, 'prepare_new', return_value=[]), patch.object(scrape,'queue_new_jobs'),
              patch.object(scrape, 'upsert_jobs') as upsert, patch.object(scrape, 'deactivate_company_jobs') as retire):
            scrape.publish_to_supabase(current, confirmed_empty_companies=['C'], verified_companies={'B'})
            retire.assert_called_once_with('test','test','B',{'https://example.org/old'})
            self.assertEqual(upsert.call_count,2)
            retire.reset_mock()
            current[0].employer_index=True
            scrape.publish_to_supabase(current, verified_companies={'A'})
            retire.assert_not_called()
