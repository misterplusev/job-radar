import runpy
import unittest
from datetime import datetime
from pathlib import Path

plan = runpy.run_path(str(Path(__file__).parents[1]/'docs/job-scrapers/recovery_tick.py'))['seconds_until_check']


class AfterRecovery(unittest.TestCase):
    run_data = dict(event='workflow_dispatch', conclusion='success', updated_at='2026-12-25T11:30:01Z',
                    display_title='sportsbook-scrape 2026-12-25T11:00:00.000Z recovery')
    completed = datetime.fromisoformat('2026-12-25T11:30:01+00:00').timestamp()

    def test_just_missed_a_tick(self):
        self.assertEqual(plan(self.run_data, self.completed+10), (self.completed,304))
        self.assertEqual(plan(self.run_data, self.completed+320)[1],0)

    def test_never_delay_failures_or_regular_runs(self):
        for patch in [dict(conclusion='failure'), dict(display_title=self.run_data['display_title'][:-9]),
                      dict(event='pull_request'), dict(display_title='custom recovery')]:
            self.assertIsNone(plan({**self.run_data, **patch}, self.completed))
        self.assertIsNone(plan(self.run_data, self.completed+340))
        self.assertIsNone(plan({}, self.completed))
