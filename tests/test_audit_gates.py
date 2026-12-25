import runpy,unittest
from pathlib import Path
assess=runpy.run_path(str(Path(__file__).parents[1]/'docs/job-scrapers/audit_gates.py'))['assess']
class Gates(unittest.TestCase):
    def test_separate_without_suppressing(self):
        feeds=['sportsbook','sports_teams','robotics','tech']
        h={'modules':[dict(id=f,warnings=[]) for f in feeds]}
        q={f:dict(warnings=[],source_window={'warnings':[]}) for f in feeds}
        q['sportsbook']['warnings']=['missing_discord_ack']
        q['robotics']['source_window']['warnings']=['unverified_sources']
        q['tech']['coverage']={'unconfirmed_24h':1}
        g=assess(h,q)
        self.assertTrue(g['infrastructure']['sportsbook'])
        self.assertFalse(g['infrastructure']['robotics'])
        self.assertTrue(g['coverage']['robotics'])
        self.assertTrue(g['coverage']['tech'])
        del q['tech']
        with self.assertRaises(ValueError):assess(h,q)
