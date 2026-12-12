import unittest
from pipeline_local import description_totals


class DescriptionCounts(unittest.TestCase):
    def test_empty_short_and_refreshable_are_distinct(self):
        rows = [{"description": text} for text in (None, " ", "a", "b"*79, "c"*80)]
        self.assertEqual(description_totals(rows), {
            "blank_descriptions": 2, "short_descriptions": 2, "described_jobs": 1,
            "without_description": 4})
