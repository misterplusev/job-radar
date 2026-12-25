import unittest
from unittest.mock import Mock
from providers import nba,nfl,official_ats

def result(data):
    r=Mock()
    r.json.return_value=data
    return r

def page(total,items):
    return result(dict(refineSearch=dict(totalHits=total,data=dict(jobs=items))))

class LeagueContracts(unittest.TestCase):
    def test_nba_requires_a_stable_total_and_unique_links(self):
        c=Mock()
        item=dict(title='Coach',applyUrl='https://example.org/job')
        for total,rows in [(1,[{}]),(2,[item,item]),(2,[item]),(0,[item]),(None,[]),(False,[])]:
            c.post.return_value=page(total,rows)
            with self.assertRaises(ValueError):nba.scrape(c)
        c.post.return_value=page(0,[])
        self.assertEqual(nba.scrape(c),[])
        items=[dict(item,applyUrl='https://example.org/'+str(i)) for i in range(nba.PAGE_SIZE)]
        c.post.side_effect=[page(len(items)+1,items),page(len(items),[])]
        with self.assertRaises(ValueError):nba.scrape(c)
    def test_nfl_missing_total_duplicate_or_truncated(self):
        c=Mock()
        item=dict(title='Coach',absolute_url='https://example.org/job')
        for data in [{},{'jobs':[]},dict(jobs=[item],meta={'total':2}),dict(jobs=[item,item],meta={'total':2})]:
            c.get.return_value=result(data)
            with self.assertRaises(ValueError):nfl.scrape(c)
        c.get.return_value=result(dict(jobs=[item],meta={'total':1}))
        self.assertEqual(len(nfl.scrape(c)),1)
    def test_icims_table_without_rows_is_not_inventory(self):
        c=Mock()
        c.get.return_value.url='https://example.org/job'
        c.get.return_value.text='<div class="iCIMS_JobsTable"></div>'
        with self.assertRaises(ValueError):official_ats.icims({'url':c.get.return_value.url},c)
