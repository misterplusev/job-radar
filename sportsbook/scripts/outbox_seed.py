#!/usr/bin/env python3
"""One-time cutover tool: queue the sportsbook jobs the old sender had not announced yet.

The old sender (Cloudflare Worker abet-jobs-watchdog) kept one value, KV key
`last_notified_first_seen_at`: the first_seen_at of the last job it announced. At cutover every
ACTIVE job with first_seen_at AFTER that value has not been announced and must be queued for the
new sender; every job at or before it must not be queued again.

    python scripts/outbox_seed.py --cursor 2026-11-13T03:18:31.445267+00:00            (report only)
    python scripts/outbox_seed.py --cursor 2026-11-13T03:18:31.445267+00:00 --apply    (insert pending rows)

Report-only is the default and writes nothing. Jobs whose first_seen_at EQUALS the cursor are listed
separately and never queued automatically: the old sender's `first_seen_at > cursor` query could
have skipped some of them at a 10-job batch boundary, and only the Discord channel shows which.
Queue those by hand with --include-url after checking the channel.

Reads SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY from the environment. Prints no credentials.
"""
from __future__ import annotations

import argparse
import sys

import requests

import scrape


def fetch(sb_url: str, key: str, table: str, params: dict) -> list:
    rows, offset = [], 0
    while True:
        r = requests.get(f"{sb_url}/rest/v1/{table}", headers=scrape.sb_headers(key),
                         params={**params, "limit": 1000, "offset": offset}, timeout=60)
        r.raise_for_status()
        page = r.json()
        rows.extend(page)
        if len(page) < 1000:
            return rows
        offset += 1000


def plan(jobs: list, queued: set, cursor: str, include_urls: set) -> dict:
    """Pure decision: which jobs get a pending row. `jobs` are active rows at or after the cursor."""
    after = [j for j in jobs if j["first_seen_at"] > cursor]
    ties = [j for j in jobs if j["first_seen_at"] == cursor]
    wanted = after + [j for j in ties if j["url"] in include_urls]
    to_queue = [j for j in wanted if (j["company"], j["url"]) not in queued]
    return {"after_cursor": after, "ties": ties,
            "already_queued": [j for j in wanted if (j["company"], j["url"]) in queued], "to_queue": to_queue}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cursor", required=True, help="exact value of KV last_notified_first_seen_at")
    ap.add_argument("--apply", action="store_true", help="insert the pending rows (default: report only)")
    ap.add_argument("--include-url", action="append", default=[], help="a job at exactly the cursor to queue as well")
    args = ap.parse_args()
    sb_url, key = scrape.sb_required_env()
    jobs = fetch(sb_url, key, "jobs", {"select": "company,title,url,location,description,ats,posted_at,scraped_at,first_seen_at",
                                       "is_active": "eq.true", "first_seen_at": f"gte.{args.cursor}",
                                       "order": "first_seen_at.asc,id.asc"})
    ledger = fetch(sb_url, key, scrape.OUTBOX_TABLE, {"select": "company,job_url", "order": "id.asc"})
    result = plan(jobs, {(r["company"], r["job_url"]) for r in ledger}, args.cursor, set(args.include_url))
    print(f"cursor                         {args.cursor}")
    print(f"active jobs after the cursor   {len(result['after_cursor'])}")
    print(f"active jobs AT the cursor      {len(result['ties'])}  (not queued unless named with --include-url)")
    for j in result["ties"]:
        print(f"    tie: {j['company']} | {j['title']} | {j['url']}")
    print(f"already in the ledger          {len(result['already_queued'])}")
    print(f"to queue                       {len(result['to_queue'])}")
    for j in result["to_queue"]:
        print(f"    {j['first_seen_at']} | {j['company']} | {j['title']}")
    if not args.apply:
        print("REPORT ONLY: nothing was written. Re-run with --apply to insert these rows as pending.")
        return 0
    rows = [{"company": j["company"], "job_url": j["url"], "payload": scrape._outbox_payload(j)} for j in result["to_queue"]]
    headers = dict(scrape.sb_headers(key), Prefer="resolution=ignore-duplicates,return=minimal")
    for start in range(0, len(rows), 100):
        r = requests.post(f"{sb_url}/rest/v1/{scrape.OUTBOX_TABLE}?on_conflict=company,job_url", headers=headers,
                          json=rows[start:start + 100], timeout=60)
        r.raise_for_status()
    print(f"APPLIED: {len(rows)} pending rows inserted into {scrape.OUTBOX_TABLE}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
