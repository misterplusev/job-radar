"""A successful slot recovery needs a subsequent scheduler observation to be auditable."""
import json
import os
from pathlib import Path
import re
import time
from datetime import datetime, timezone
from urllib.request import urlopen

ENDPOINT = 'https://abet-jobs-scheduler.abetscrape.workers.dev/health'


def seconds_until_check(run, now):
    if (run.get('conclusion') != 'success' or run.get('event') != 'workflow_dispatch' or
        not re.fullmatch(r'(job-radar|sportsbook-scrape|sports-teams) \d{4}-\d\d-\d\dT\d\d:\d\d:00\.000Z recovery',
                         run.get('display_title') or '')):
        return None
    completed = datetime.fromisoformat(run['updated_at'].replace('Z', '+00:00')).timestamp()
    if completed > now + 5 or now - completed > 335:
        return None
    # The scheduler polls every five minutes. Leave time to fetch GitHub's state.
    target = (int(completed) // 300 + 1) * 300 + 15
    return completed, max(0, min(315, target-now))


def main():
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    run = event.get('workflow_run') or {}
    plan = seconds_until_check(run, time.time())
    if not plan:
        return
    completed, delay = plan
    result = {'run': run['id'], 'completed': run['updated_at'], 'delay_seconds': 0}
    try:
        with urlopen(ENDPOINT, timeout=10) as response:
            tick = json.load(response)['last_scheduler_tick']
        result['initial_tick'] = tick
        if datetime.fromisoformat(tick.replace('Z', '+00:00')).timestamp() <= completed:
            result['delay_seconds'] = delay
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        result['initial_tick'] = 'unknown'
    Path('recovery-tick.json').write_text(json.dumps(result))
    print('Recovery observation', result, flush=True)
    # The normal live audit still runs unchanged, including every overdue warning.
    time.sleep(result['delay_seconds'])


if __name__ == '__main__':
    main()
