import unittest
from scrape import _bounded_chunks
class Limit(unittest.TestCase):
    def test_size(self):
        rows=['https://example.org/'+str(n)+'?q='+'a&b '*63 for n in range(40)]
        chunks=list(_bounded_chunks('https://example.org','Bally',rows))
        self.assertGreater(len(chunks),1)
        self.assertEqual(sum(chunks,[]),rows)
        with self.assertRaises(ValueError):
            list(_bounded_chunks('https://example.org','Bally',['https://example.org/'+'x'*6000]))
