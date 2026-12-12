import unittest
from providers import PROVIDERS


class IntegrityTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(len(PROVIDERS), 24)
        self.assertEqual(len({p.company for p in PROVIDERS}), 24)
