"""Cache previously observed public dates for the hosted robotics provider only."""
import json
import os
from pathlib import Path
import sys
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jobradar.providers.impulse_dates import CACHE, POST, timestamp


def main():
    url = os.environ['SUPABASE_URL'].rstrip('/')
    key = os.environ['JOBS_RENDER_PUBLISHABLE']
    if (url != 'https://alxgteasytezekyunyjk.supabase.co' or not key.startswith('sb_publishable_')
            or os.environ.get('GITHUB_ACTIONS') != 'true'):
        raise RuntimeError('Expected the hosted public reader')
    response = requests.get(url + '/rest/v1/robotics_jobs', headers={'apikey': key},
                            params={'select': 'url,posted_at', 'company': 'eq.Impulse Space',
                                    'is_active': 'eq.true', 'posted_at': 'not.is.null', 'limit': '1000'},
                            timeout=20, allow_redirects=False)
    if response.status_code not in (200, 206):
        raise RuntimeError('Public date cache unavailable')
    dates = {r['url']: timestamp(r['posted_at']) for r in response.json()
             if POST.fullmatch(r['url']) and timestamp(r['posted_at'])}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(dates), encoding='utf-8')
    print('Employer dates already recorded', len(dates))


if __name__ == '__main__':
    main()
