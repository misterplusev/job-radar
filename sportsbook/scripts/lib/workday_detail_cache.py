"""Select missing employer descriptions first and verify stored coverage without reading their text."""
from lib.iso_time import read_timestamp
import hashlib
import json
from datetime import datetime, timedelta, timezone

import requests

WORKDAY_COMPANIES = ("BetMGM", "Betway", "Hard Rock Bet")
REFRESH_AGE = timedelta(days=7)


def read_index(url, headers, companies):
    names = sorted(set(companies).intersection(WORKDAY_COMPANIES))
    if not names:
        return {}
    params = {
        "select": "url,title,verified:source_payload->>workday_detail_verified_at,signature:source_payload->>workday_listing_signature",
        "company": "in.(" + ",".join('"' + name + '"' for name in names) + ")",
        "is_active": "eq.true",
        "or": "(description.match.[[:graph:]],description_clean.match.[[:graph:]],description_raw.match.[[:graph:]])",
        "order": "id.asc", "limit": 500,
    }
    rows = {}
    for offset in range(0, 20000, 500):
        response = requests.get(url.rstrip("/") + "/rest/v1/jobs", headers=headers,
                                params={**params, "offset": offset}, timeout=(5, 20))
        response.raise_for_status()
        page = response.json()
        if not isinstance(page, list):
            raise ValueError("Invalid saved Workday detail index")
        rows.update((row["url"], row) for row in page)
        if len(page) < 500:
            return rows
    raise ValueError("Workday detail index exceeded its bounded pagination limit")


def signature(posting):
    fields = [" ".join(str(posting.get(key) or "").split()) for key in ("title", "locationsText")]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


def ordered_details(listings, base_url, index):
    now = datetime.now(timezone.utc)
    plan = []
    for posting in listings:
        url = base_url + posting["externalPath"]
        key = signature(posting)
        saved = index.get(url)
        changed = bool(saved and (
            saved.get("signature") != key if saved.get("signature")
            else " ".join((saved.get("title") or "").split()) != " ".join((posting.get("title") or "").split())
        ))
        stamp = saved.get("verified") if saved else None
        try:
            verified = read_timestamp(stamp) if stamp else None
            recent = verified is not None and now - REFRESH_AGE <= verified <= now
        except (TypeError, ValueError, AttributeError):
            recent = False
        cached = bool(saved) and not changed
        due = not cached or not recent
        priority = 0 if not saved else 1 if changed else 2 if due else 3
        plan.append((priority, stamp or "", url, posting, key, cached, due))
    for _, _, _, posting, key, cached, due in sorted(plan, key=lambda row: row[:3]):
        yield posting, key, cached, due
