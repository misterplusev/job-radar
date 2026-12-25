"""Recover only blank descriptions for existing, active, identity-matched listings."""
import json
import os
import subprocess
import time
from collections import defaultdict, Counter
from pathlib import Path

import requests

from jobradar import publish
from jobradar.fetch_worker import fetch_provider
from jobradar.providers import build_providers
from jobradar.observations import PartialBoard

LIMIT = min(1500, publish.BACKFILL_PER_RUN)
ALLOWED = {"greenhouse", "ashby", "lever"}


def prepared(row, job):
    if (job.company, job.title, job.url, job.source, job.provider_slug) != (
            row["company"], row["title"], row["url"], row["ats"], row["slug"]):
        return None
    body = job.description
    if not body or not 80 <= len(body.strip()) <= 100000 or "\x00" in body:
        return None
    current = publish.serialize(job)
    publish.keep_stored_posted_at(current, row)
    return dict(id=row["id"], url=job.url, title=job.title, employer=job.company, slug=job.provider_slug,
                ats=job.source, old_hash=row["old_hash"], fingerprint=publish._content_hash(current), body=body)


def batches(rows):
    if len(rows) > LIMIT or len({x["id"] for x in rows}) != len(rows):
        raise ValueError("Invalid repair plan")
    batch, size = [], 0
    for row in rows:
        cost = len(json.dumps(row).encode()) + 16
        if cost > 1100000:
            raise ValueError("Oversized description")
        if size + cost > 1100000 or len(batch) == 75:
            yield batch
            batch, size = [], 0
        batch.append(row)
        size += cost
    if batch:
        yield batch


def read(client, root, workday=False):
    cursor = 0
    while True:
        response = client.get(root + "/robotics_jobs", timeout=35, allow_redirects=False, params={
            "select":"id,title,url,company,location,ats,posted_at,slug:source_payload->>provider_slug,old_hash:source_payload->>content_hash_v2",
            "is_active":"eq.true", "ats":"eq.workday" if workday else "in.(greenhouse,ashby,lever)",
            "or":'(description.is.null,description.eq."")',
            "order":"id.asc", "id":f"gt.{cursor}", "limit":600})
        response.raise_for_status()
        page = response.json()
        if not page:
            return
        for row in page:
            if row["id"] <= cursor:
                raise ValueError("Non-advancing pagination")
            cursor = row["id"]
            yield row


def plan(rows, providers):
    groups = defaultdict(dict)
    for row in rows:
        groups[(row["ats"], row["slug"])][row["url"]] = row
    selected, totals = [], Counter()
    for key, pending in sorted(groups.items(), key=lambda item:-len(item[1])):
        if len(selected) >= LIMIT:
            break
        if key not in providers or key[0] not in ALLOWED:
            totals["failed_sources"] += 1
            print("Deferred unregistered or retired provider", key[0], key[1])
            continue
        try:
            jobs = fetch_provider(providers[key], "description-only", timeout=180)
        except PartialBoard as partial:
            jobs = partial.jobs
            totals["partial_sources"] += 1
        except (RuntimeError, ValueError, TimeoutError, subprocess.TimeoutExpired) as exc:
            print("Deferred", key[0], key[1], type(exc).__name__)
            totals["failed_sources"] += 1
            continue
        by_url = {j.url:j for j in jobs}
        if len(by_url) != len(jobs):
            raise ValueError("Ambiguous listing URLs")
        used = 0
        for url,row in pending.items():
            if len(selected) >= LIMIT:
                break
            candidate = prepared(row, by_url[url]) if url in by_url else None
            if candidate:
                selected.append(candidate)
                used += 1
            else:
                totals["no_matching_text"] += 1
        print(key[0], key[1], "blank", len(pending), "matched", used, flush=True)
    return selected, totals


def main():
    if os.getenv("GITHUB_ACTIONS") != "true" or os.getenv("GITHUB_REF") != "refs/heads/master":
        raise RuntimeError("Hosted production workflow only")
    url,key = publish.supabase_env()
    if url != "https://alxgteasytezekyunyjk.supabase.co":
        raise RuntimeError("Unexpected database")
    root = url + "/rest/v1"
    with requests.Session() as client:
        client.headers.update(publish._headers(key))
        workday = os.environ.get("ACTION") == "workday"
        before = list(read(client, root, workday))
        if workday:
            from .models import Job
            from .workday_details import enrich
            candidates = [Job(company=r["company"],title=r["title"],url=r["url"],source=r["ats"],
                              location=r["location"],posted_at=r["posted_at"],provider_slug=r["slug"])
                          for r in before]
            reports = enrich(candidates, per_board=160, seconds=220)
            rows = [item for r,j in zip(before,candidates) if (item:=prepared(r,j)) is not None]
            totals = Counter(failed_sources=sum(bool(v["unavailable"]) for v in reports.values()))
            totals["boards"] = reports
        else:
            providers = build_providers(json.loads(Path("config/targets.json").read_text()))
            rows, totals = plan(before, {(p.source,p.provider_slug):p for p in providers})
        applied = os.environ.get("ACTION") in ("fill","workday")
        receipt = dict(run_id=os.environ["GITHUB_RUN_ID"], blank_before=len(before), matched=len(rows),
                       apply=applied, written=0, **totals)
        path = Path("description-receipt.json")
        def save():
            path.write_text(json.dumps(receipt,indent=2))
            print("RECEIPT",json.dumps(receipt),flush=True)
        save()
        if applied:
            for batch in batches(rows):
                result = client.post(root + "/rpc/fill_robotics_job_text", json={"p_rows":batch},
                                     timeout=45, allow_redirects=False)
                result.raise_for_status()
                count = result.json()
                if type(count) is not int or count != len(batch):
                    raise ValueError("Concurrent change or unmatched row, re-read required")
                receipt["written"] += count
                path.write_text(json.dumps(receipt,indent=2))
                time.sleep(0.35)
            after = {r["id"] for r in read(client, root, workday)}
            receipt["blank_after"] = len(after)
            receipt["still_blank"] = len(after.intersection(r["id"] for r in rows))
            save()
            if receipt["still_blank"] or len(after)+receipt["written"] != len(before):
                raise ValueError("Reconciliation failed")
        if totals["failed_sources"] or totals["partial_sources"]:
            raise RuntimeError("One or more sources incomplete or detail access unavailable")


if __name__ == "__main__":
    main()
