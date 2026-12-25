"""UltiPro / UKG public job board API.

Verified 2026-11-08 against the Houston Astros:
    POST https://recruiting2.ultipro.com/HOU1000/JobBoard/<boardGuid>/JobBoardView/LoadSearchResults
      {"opportunitySearch": {"Top": 100, "Skip": 0, "QueryString": "", "OrderBy": [], "Filters": []}}
      -> {"opportunities": [{"Id","Title","PostedDate","Locations":[{"LocalizedName"}],
                             "BriefDescription","RequisitionNumber","JobCategoryName"}],
          "totalCount": 24}

Portal identifiers come from each club's own careers page (see mlb_clubs.json), so the mapping
is first-party rather than guessed.
"""
from __future__ import annotations

from typing import Optional

import requests

from providers.base import Job, ConfirmedEmpty, listing_count

UA = {'User-Agent': 'ABET-TeamsJobs/1.0 (+https://abet-dashboard.vercel.app)',
      'Accept': 'application/json', 'Content-Type': 'application/json'}


def scrape(league: str, team: str, company_id: str, board_guid: str,
           session: Optional[requests.Session] = None, timeout: int = 45,
           host: str = 'recruiting2.ultipro.com', page_size: int = 100) -> list[Job]:
    client = session or requests.Session()
    url = f'https://{host}/{company_id}/JobBoard/{board_guid}/JobBoardView/LoadSearchResults'
    out: list[Job] = []
    skip = 0
    total = None
    for _ in range(100):
        body = {'opportunitySearch': {'Top': page_size, 'Skip': skip, 'QueryString': '',
                                      'OrderBy': [], 'Filters': []}}
        resp = client.post(url, json=body, headers=UA, timeout=timeout)
        resp.raise_for_status()
        data = resp.json() or {}
        if not isinstance(data.get('opportunities'),list) or 'totalCount' not in data:
            raise ValueError('Unrecognized UKG jobs response')
        opps = data.get('opportunities') or []
        count = listing_count(data['totalCount'])
        if total is not None and count != total:
            raise ValueError('UKG total changed during pagination')
        total = count
        for o in opps:
            if not str(o.get('Id') or '').strip() or not str(o.get('Title') or '').strip():
                raise ValueError('Missing UKG posting identity or title')
            locs = o.get('Locations') or []
            loc = ', '.join({l.get('LocalizedName', '') for l in locs if isinstance(l, dict) and l.get('LocalizedName')})
            out.append(Job(
                league=league,
                team=team,
                title=(o.get('Title') or '').strip(),
                url=(f'https://{host}/{company_id}/JobBoard/{board_guid}/OpportunityDetail'
                     f'?opportunityId={o.get("Id")}'),
                location=loc or None,
                description_clean=(o.get('BriefDescription') or '').strip(),
                posted_at=o.get('PostedDate'),
                platform='ultipro',
            ))
        skip += len(opps)  # a board may return fewer rows than asked for
        if not opps and len(out)<total:raise ValueError('Incomplete UKG pagination')
        if not opps or skip >= total:
            break
    else:raise ValueError('UKG pagination limit reached')
    # Only a complete reading may close the jobs it does not list.
    if len(out) != total or len({job.url for job in out}) != len(out):
        raise ValueError(f'Incomplete UKG listing: {len(out)} rows read, {total} advertised')
    return ConfirmedEmpty() if total == 0 and not out else out
