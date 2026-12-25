import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from copy import copy
from dataclasses import replace
from typing import Dict, List

import requests

sys.path.append(str(Path(__file__).resolve().parents[2]))
from jobradar import employer
from requests import HTTPError, RequestException

from provider_runner import ProviderReceipt, ProviderRun, judge_blocked, run_providers
from providers import PROVIDERS
from providers._role_filter import filter_enabled, is_corporate_role
from providers.base import Job
from lib.iso_time import read_timestamp
from lib.workday_http import diagnostic_summary
from lib.workday_detail_cache import read_index as read_workday_detail_index

DISCORD_WEBHOOK_JOBS = os.environ.get("DISCORD_WEBHOOK_JOBS", "").strip()


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def utc_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sb_required_env():
    sb_url = (os.environ.get("SUPABASE_URL") or "").rstrip("/")
    sb_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or ""
    if not sb_url or not sb_key:
        raise RuntimeError("Missing SUPABASE_URL and/or SUPABASE_SERVICE_ROLE_KEY in environment.")
    return sb_url, sb_key


def sb_headers(service_key: str):
    return {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
    }


def fetch_existing_jobs(sb_url: str, sb_key: str, company: str):
    url = f"{sb_url}/rest/v1/jobs"
    all_rows = []
    offset = 0
    limit = 1000
    while True:
        response = requests.get(
            url,
            headers=sb_headers(sb_key),
            params={
                "company": f"eq.{company}",
                "select": "url,title,location,is_active,posted_at,first_seen_at,date_basis:source_payload->>date_basis",
                "order": "id.asc",
                "limit": limit,
                "offset": offset,
            },
            timeout=120,
        )
        response.raise_for_status()
        rows = response.json()
        if not rows:
            break
        all_rows.extend(rows)
        if len(rows) < limit:
            break
        offset += limit
    return all_rows


def _patch_deactivate(sb_url: str, sb_key: str, company: str, params: dict) -> int:
    """One PATCH. Returns rows affected; raises on unrecoverable failure."""
    url = f"{sb_url}/rest/v1/jobs"
    headers = {**sb_headers(sb_key), "Prefer": "return=representation,count=exact"}
    payload = {"is_active": False}
    try:
        r = requests.patch(url, headers=headers, params=params,
                           json={**payload, "closed_at": now_iso()}, timeout=120)
        r.raise_for_status()
    except HTTPError as e:
        resp = e.response
        if resp is not None and resp.status_code == 400 and "closed_at" in (resp.text or "").lower():
            print(f"[PUBLISH] 'closed_at' column missing; falling back for {company}")
            r = requests.patch(url, headers=headers, params=params, json=payload, timeout=120)
            r.raise_for_status()
        else:
            body = (e.response.text[:200] if e.response is not None else "")
            raise RuntimeError(f"{e} :: {body}") from e
    cr = r.headers.get("Content-Range", "")
    try:
        return int(cr.split("/")[0].split("-")[-1]) + 1 if cr and not cr.startswith("*") else 0
    except Exception:
        return 0


# DEACTIVATION FIX 2026-08-10.
# The previous version put EVERY removed URL into a single `url=in.(...)` query string.
# With a large removal set that produced a ~100KB URL and PostgREST returned 400 —
# observed live in run 31365392581:
#     [PUBLISH] deactivate failed for DraftKings: 400 Client Error: Bad Request
#     .../jobs?company=eq.DraftKings&url=in.%28<hundreds of encoded URLs>
# The failure was then swallowed, so NOTHING was ever deactivated for any company with a
# sizeable delta. Hard Rock stayed at 1,089 active rows even though that run legitimately
# scraped only 157 (932 correctly skipped by the filter).
# Two corrections: chunk the URL list, and double-quote each value so URLs containing
# reserved characters (, ( ) do not break PostgREST's `in.()` parsing.
DEACTIVATE_CHUNK = 40


def _url_filter(chunk):
    return 'in.(' + ','.join('"' + u.replace(chr(92),chr(92)*2).replace('"',chr(92)+'"') + '"' for u in chunk) + ')'


def _bounded_chunks(sb_url,company,todo):
    from urllib.parse import urlencode
    def fits(items):
        params={'company':'eq.'+company,'is_active':'eq.true','url':_url_filter(items),'select':'id'}
        return len((sb_url+'/rest/v1/jobs?'+urlencode(params)).encode())<=6000
    batch=[]
    for url in todo:
        if not fits([url]):raise ValueError('A listing URL exceeds the encoded PATCH budget')
        if batch and (len(batch)>=DEACTIVATE_CHUNK or not fits(batch+[url])):
            yield batch
            batch=[]
        batch.append(url)
    if batch:yield batch


def deactivate_company_jobs(sb_url: str, sb_key: str, company: str, urls: set | None = None):
    # MERGE 2026-08-12 — combining two independently-correct fixes.
    #
    # The 2026-08-10 chunking (above) is kept: without it, deactivation silently failed for
    # every company with a sizeable delta, which is how Hard Rock sat at 1,089 active rows.
    #
    # The Codex branch replaced the swallowed error with a bare `raise`. That instinct is
    # right — a failure nobody sees is the whole reason this went unnoticed for 22 days —
    # but applied per-chunk it would abort on the first bad chunk and leave the rest of the
    # removals unprocessed, turning a partial failure into a bigger one.
    #
    # So: process EVERY chunk, then raise once at the end if any failed. Partial progress is
    # preserved and the failure still reaches the caller, where the manifest records it.
    if not urls:
        n = _patch_deactivate(sb_url, sb_key, company,
                              {"company": f"eq.{company}", "is_active": "eq.true"})
        print(f"[PUBLISH] deactivated {n} rows for {company} (full sweep)")
        return

    todo = sorted(urls)
    done = failed = 0
    errors: list[str] = []
    batches=list(_bounded_chunks(sb_url,company,todo))
    for i,chunk in enumerate(batches,1):
        quoted = _url_filter(chunk)[4:-1]
        try:
            # Only rows still marked active are closed. Without this filter every
            # historical closed row was re-updated, and its closed_at overwritten,
            # on every run. `select=id` keeps the response to ids instead of full rows.
            done += _patch_deactivate(sb_url, sb_key, company,
                                      {"company": f"eq.{company}", "is_active": "eq.true",
                                       "url": f"in.({quoted})", "select": "id"})
        except Exception as e:
            failed += len(chunk)
            msg = f"chunk {i}: {e}"
            errors.append(msg)
            print(f"[PUBLISH] deactivate {msg} failed for {company}")
    print(f"[PUBLISH] deactivated {done}/{len(todo)} rows for {company}"
          + (f" ({failed} in failed chunks)" if failed else ""))
    if errors:
        raise RuntimeError(
            f"deactivate: {failed}/{len(todo)} rows failed for {company} :: " + " | ".join(errors[:3])
        )


def upsert_jobs(sb_url: str, sb_key: str, jobs, batch_size: int = 100):
    url = f"{sb_url}/rest/v1/jobs?on_conflict=company,url"
    total_batches = (len(jobs) - 1) // batch_size + 1
    upsert_headers = sb_headers(sb_key)
    upsert_headers["Prefer"] = "resolution=merge-duplicates"
    for i in range(0, len(jobs), batch_size):
        batch = jobs[i : i + batch_size]
        for attempt in range(3):
            try:
                response = requests.post(url, headers=upsert_headers, json=batch, timeout=120)
                response.raise_for_status()
                print(f"[PUBLISH] upserted batch {i//batch_size + 1}/{total_batches} ({len(batch)} jobs)")
                break
            except HTTPError as e:
                resp = e.response
                if resp is not None and resp.status_code in (429, 500, 502, 503, 504):
                    wait = 3 * (attempt + 1)
                    print(f"[PUBLISH] {resp.status_code} on batch {i//batch_size + 1}, retry {attempt+1} in {wait}s")
                    # Codex 2026-08-12: after the last retry this used to fall out of the
                    # loop and continue as if the batch had been written. Surface it.
                    if attempt == 2:
                        raise
                    time.sleep(wait)
                    continue
                if resp is not None and resp.status_code == 400:
                    body = resp.text or ""
                    print(f"[PUBLISH] 400 on batch {i//batch_size + 1}/{total_batches}: {body[:500]}")
                    if "ats" in body.lower():
                        print(f"[PUBLISH] 'ats' column missing; retrying batch without ats field")
                        for job in batch:
                            job.pop("ats", None)
                        try:
                            fallback_headers = sb_headers(sb_key)
                            fallback_headers["Prefer"] = "resolution=merge-duplicates"
                            response = requests.post(url, headers=fallback_headers, json=batch, timeout=120)
                            response.raise_for_status()
                            print(f"[PUBLISH] upserted batch {i//batch_size + 1}/{total_batches} (without ats)")
                            break
                        except HTTPError as e2:
                            raise e2
                        break
                raise
    return response


BASE_LOGO_URL = "https://sportsbook-jobs-dashboard.vercel.app/logos"

LOGO_URLS: dict[str, str] = {
    "DraftKings": f"{BASE_LOGO_URL}/draftkings_com.png",
    "FanDuel": f"{BASE_LOGO_URL}/fanduel.png",
    "BetMGM": f"{BASE_LOGO_URL}/betmgm_icon.png",
    "Caesars": f"{BASE_LOGO_URL}/caesars_com.png",
    "BetRivers (Rush Street Interactive)": f"{BASE_LOGO_URL}/betrivers_com.png",
    "PENN Interactive (ESPN BET / theScore)": f"{BASE_LOGO_URL}/thescore.svg",
    "Fliff": f"{BASE_LOGO_URL}/getfliff_com.webp",
    "bet365": f"{BASE_LOGO_URL}/bet365_com.webp",
    "Betway": f"{BASE_LOGO_URL}/betway_com.webp",
    "Hard Rock Bet": f"{BASE_LOGO_URL}/hardrock.svg",
    "Wynn Resorts": f"{BASE_LOGO_URL}/wynnbet_com.png",
    "Betr": f"{BASE_LOGO_URL}/betr_app.png",
    "Fanatics Betting & Gaming": f"{BASE_LOGO_URL}/fanatics_red.svg",
    "PrizePicks": f"{BASE_LOGO_URL}/prizepicks_icon.svg",
    "Underdog Fantasy": f"{BASE_LOGO_URL}/underdogfantasy_com.svg",
    "Kalshi": f"{BASE_LOGO_URL}/kalshi_com.svg",
    "Novig": f"{BASE_LOGO_URL}/novig.png",
    "Sleeper": f"{BASE_LOGO_URL}/sleeper.png",
    "Kambi": f"{BASE_LOGO_URL}/kambi.png",
    "Bally's Corporation": f"{BASE_LOGO_URL}/ballys.png",
    "Rebet": f"{BASE_LOGO_URL}/rebet.png",
    "Chalk": f"{BASE_LOGO_URL}/chalkboard.svg",
    "Chalkboard": f"{BASE_LOGO_URL}/chalkboard.svg",
    "Dabble": f"{BASE_LOGO_URL}/dabble.webp",
    "ProphetX": f"{BASE_LOGO_URL}/prophetx.png",
}

def company_logo_url(company: str) -> str | None:
    return LOGO_URLS.get(company)


# COMMON DISCORD SENDER (queue side)
# The Space cannot reach Discord, so this scraper never posts job messages itself. When
# SPORTSBOOK_OUTBOX=1 it writes one row per new job to sportsbook_job_notifications; the
# `sportsbook-deliver` workflow in misterplusev/job-radar is the single sender that drains
# that table (same code as robotics and tech) and records the Discord message ID.
# With SPORTSBOOK_OUTBOX unset nothing is queued and behaviour is exactly as before.
OUTBOX_TABLE = "sportsbook_job_notifications"
DISCORD_LOGO_BASE = "https://sportsbook-master-list.vercel.app/logos"
# Same logo files the sportsbook Discord messages use today (watchdog LOGO_FILE).
DISCORD_LOGO_FILES: dict[str, str] = {
    "Bally's Corporation": "ballybet.png",
    "BetMGM": "betmgm_com_uk.png",
    "BetRivers (Rush Street Interactive)": "betrivers.png",
    "Betr": "betr_app.png",
    "Betway": "betway_com_horse.png",
    "Caesars": "caesars.png",
    "Chalkboard": "chalkboard_io.png",
    "Dabble": "dabble_com.webp",
    "DraftKings": "draftkings.png",
    "FanDuel": "fanduel.png",
    "Fanatics Betting & Gaming": "fanatics_com_google.png",
    "Fliff": "fliff_com.png",
    "Hard Rock Bet": "hardrock_bet.png",
    "Kalshi": "kalshi_com_256.png",
    "Kambi": "kambi_com.png",
    "Novig": "novig_com.png",
    "PENN Interactive (ESPN BET / theScore)": "thescore.png",
    "PrizePicks": "prizepicks_com.png",
    "ProphetX": "prophetx_co.png",
    "Rebet": "rebet_app.png",
    "Sleeper": "sleeper_com.png",
    "Underdog Fantasy": "underdogfantasy_com.png",
    "Wynn Resorts": "wynnbet_com.png",
    "bet365": "bet365_com.webp",
}


def outbox_enabled() -> bool:
    return os.environ.get("SPORTSBOOK_OUTBOX", "").strip() == "1"


def _outbox_payload(job: dict) -> dict:
    """What the sender needs to build the message. The description is cut to what a
    message shows (350 characters) so the queue never stores a second full copy."""
    description = " ".join((job.get("description") or "").split())
    if len(description) > 350:
        description = description[:347] + "..."
    company = job.get("company") or ""
    logo = DISCORD_LOGO_FILES.get(company)
    return {
        "company": company,
        "title": job.get("title"),
        "url": job.get("url"),
        "location": job.get("location"),
        "description": description,
        "ats": job.get("ats"),
        "posted_at": job.get("posted_at") if (job.get("source_payload") or {}).get("date_basis") == "employer" else None,
        "scraped_at": job.get("scraped_at"),
        "logo_url": f"{DISCORD_LOGO_BASE}/{logo}" if logo else None,
    }


def queue_new_jobs(sb_url: str, sb_key: str, new_jobs, *, post=None) -> int:
    """Record delivery intent BEFORE the jobs are saved (same order as robotics and tech).

    If saving then fails, the row stays pending and the sender skips it until the job
    exists. If this call fails, the jobs are not saved either, so the next run still
    sees them as new and queues them then. A job already queued is left untouched.
    """
    if not outbox_enabled():
        return 0
    # Every new job is queued. The sender this replaces (the watchdog Worker) announces every
    # active job it has not announced yet and has no posting-age filter, so neither does this.
    rows = [{"company": job["company"], "job_url": job["url"], "payload": _outbox_payload(job)}
            for job in new_jobs]
    headers = dict(sb_headers(sb_key), Prefer="resolution=ignore-duplicates,return=minimal")
    endpoint = f"{sb_url}/rest/v1/{OUTBOX_TABLE}?on_conflict=company,job_url"
    for start in range(0, len(rows), 100):
        response = (post or requests.post)(endpoint, headers=headers, json=rows[start:start + 100], timeout=60)
        response.raise_for_status()
    if rows:
        print(f"[OUTBOX] queued {len(rows)} new jobs for Discord delivery")
    return len(rows)


def _discord_embed(job):
    title = (job.get("title") or "New job posting")[:256]
    description = " ".join((job.get("description") or "").split())
    if len(description) > 350:
        description = description[:347] + "..."
    url = (job.get("url") or "")[:2048]
    company = job.get("company") or "Unknown"
    ats = job.get("ats")
    embed = {
        "title": title,
        "url": url or None,
        "description": description or "New sportsbook job discovered.",
        "color": 0x38BDF8,
        "fields": [
            {"name": "Company", "value": company[:256], "inline": True},
            {"name": "Location", "value": (job.get("location") or "Unknown")[:1024], "inline": True},
        ],
    }
    if ats:
        embed["fields"].insert(0, {"name": "Source", "value": ats[:256], "inline": True})
    posted_at = job.get("posted_at")
    if posted_at:
        embed["fields"].append({"name": "Posted", "value": posted_at[:256], "inline": True})
    embed["footer"] = {"text": "ABET Sportsbook Jobs Monitor"}
    embed["timestamp"] = posted_at or job.get("scraped_at") or now_iso()
    logo_url = company_logo_url(company)
    if logo_url:
        embed["thumbnail"] = {"url": logo_url}
    return embed


POSTED_DAYS_MAX = 14

def _is_recently_posted(posted_at_str: str | None) -> bool:
    if not posted_at_str:
        return False
    try:
        dt = read_timestamp(posted_at_str, require_offset=False)
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=POSTED_DAYS_MAX)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return cutoff <= dt <= now
    except (ValueError, TypeError):
        return False

# SECRET-LEAK FIX 2026-08-12.
# requests embeds the full request URL in its exception text, so printing an
# exception from a webhook POST wrote the ENTIRE Discord webhook — token and all —
# into the run log. That is exactly how the live webhook ended up in a transcript.
# Never format a raw exception from a call whose URL carries credentials.
def _redact(exc) -> str:
    return re.sub(r"https?://\S+", "<redacted-url>", str(exc))


def notify_new_jobs(
    new_jobs,
    *,
    webhook_url: str | None = None,
    post=None,
    sleep_fn=time.sleep,
):
    webhook = (
        webhook_url
        if webhook_url is not None
        else os.environ.get("DISCORD_WEBHOOK_JOBS", DISCORD_WEBHOOK_JOBS)
    ).strip()
    if not webhook:
        print("[DISCORD] DISCORD_WEBHOOK_JOBS not configured; skipping new job alerts")
        return None
    new_jobs = [j for j in new_jobs if _is_recently_posted(j.get("posted_at"))]
    if not new_jobs:
        print("[DISCORD] No recently posted jobs to announce")
        return None

    request_post = post or requests.post
    all_chunks_ok = True
    chunk_size = 5
    for idx in range(0, len(new_jobs), chunk_size):
        chunk = new_jobs[idx : idx + chunk_size]
        payload = {
            "content": f"New sportsbook jobs discovered: {len(chunk)}",
            "embeds": [_discord_embed(job) for job in chunk],
        }
        for attempt in range(3):
            try:
                response = request_post(webhook, json=payload, timeout=30)
            except RequestException as exc:
                if attempt < 2:
                    wait = 3 * (attempt + 1)
                    print(f"[DISCORD] transient request failure; retrying in {wait}s: {_redact(exc)}")
                    sleep_fn(wait)
                    continue
                print(f"[DISCORD] request failed after retries: {_redact(exc)}")
                all_chunks_ok = False
                break

            if response.status_code == 429 or response.status_code >= 500:
                if attempt == 2:
                    print(f"[DISCORD] HTTP {response.status_code} after retries")
                    all_chunks_ok = False
                    break
                wait = 3 * (attempt + 1)
                print(f"[DISCORD] HTTP {response.status_code} on chunk {idx//chunk_size + 1}, retrying in {wait}s")
                sleep_fn(wait)
                continue
            try:
                response.raise_for_status()
            except RequestException as exc:
                print(f"[DISCORD] permanent HTTP failure: {exc}")
                all_chunks_ok = False
            break
        sleep_fn(0.5)

    if all_chunks_ok:
        print(f"[DISCORD] Posted {len(new_jobs)} new sportsbook jobs")
    else:
        print("[DISCORD] One or more notification chunks failed; database publication remains valid")
    return all_chunks_ok


def serialize_job(job: Job) -> Dict:
    d = {
        "company": job.company,
        "title": job.title,
        "url": job.url,
        "location": job.location,
        # ONE copy of the description. source_payload used to repeat it twice
        # (description_raw, description_clean); nothing read those copies and they
        # were half of this table in a database with a 500 MB free limit.
        "description": job.description or job.description_clean or "",
        "is_active": job.is_active,
        "last_seen_at": now_iso(),
        "scraped_at": now_iso(),
        "source_payload": {},
    }
    if job.workday_listing_signature and not job.detail_unavailable:
        d["source_payload"] = {"workday_detail_verified_at": now_iso(),
                               "workday_listing_signature": job.workday_listing_signature}
    d["ats"] = job.ats
    d["posted_at"] = job.posted_at
    # Clear stale closed_at on (re)activation. Without this, a job that disappears and
    # later reappears keeps its old closed_at forever (85 active rows carried one on 2026-10-05).
    d["closed_at"] = None
    return d


def resolve_trigger_source(explicit: str | None = None) -> str:
    configured = (explicit or os.environ.get("ABET_TRIGGER_SOURCE") or "").strip()
    if configured:
        return configured
    if os.environ.get("GITHUB_ACTIONS", "").lower() == "true":
        event = os.environ.get("GITHUB_EVENT_NAME", "unknown")
        return f"github_actions:{event}"
    if os.environ.get("SPACE_ID") or os.environ.get("HF_SPACE_ID"):
        return "huggingface_space"
    return "manual"


def provider_timeout_seconds(explicit: float | None = None) -> float:
    raw = explicit if explicit is not None else os.environ.get("ABET_PROVIDER_TIMEOUT_SECONDS", "180")
    value = float(raw)
    if value <= 0:
        raise ValueError("provider timeout must be greater than zero")
    return value


def record_scrape_run(
    sb_url: str,
    sb_key: str,
    provider: str,
    status: str,
    job_count: int,
    error_summary: str = "",
    trigger_source: str | None = None,
    *,
    post=None,
    receipt=None,
):
    body = {
        "provider": provider,
        "status": status,
        "job_count": job_count,
        "trigger_source": resolve_trigger_source(trigger_source),
    }
    if receipt is not None and receipt.started_at and receipt.finished_at:
        body.update(started_at=receipt.started_at, finished_at=receipt.finished_at,
                    metadata={"run_id": os.getenv("ABET_JOBS_RUN_ID"), "slot": os.getenv("ABET_SCHEDULER_SLOT"),
                              "duration_ms": receipt.duration_ms, "detail_missing": receipt.detail_missing,
                              "employer_index": receipt.employer_index, "last_verified_at": receipt.last_verified_at})
    if error_summary:
        body["error_summary"] = error_summary
    response = (post or requests.post)(
        f"{sb_url}/rest/v1/job_scrape_runs",
        headers=sb_headers(sb_key),
        json=body,
        timeout=30,
    )
    response.raise_for_status()
    return response


def read_last_success(providers, *, get=None) -> dict:
    """Newest successful read of each named source, from the run log: {provider: ISO time or None}."""
    sb_url, sb_key = sb_required_env()
    found = {}
    for provider in providers:
        response = (get or requests.get)(
            f"{sb_url}/rest/v1/job_scrape_runs", headers=sb_headers(sb_key), timeout=30,
            params={"provider": f"eq.{provider}", "status": "eq.success", "select": "started_at",
                    "order": "started_at.desc", "limit": 1})
        response.raise_for_status()
        rows = response.json()
        found[provider] = rows[0]["started_at"] if rows else None
    return found


def record_provider_receipts(receipts, trigger_source: str, *, post=None) -> list[str]:
    sb_url, sb_key = sb_required_env()
    errors = []
    for receipt in receipts:
        try:
            record_scrape_run(
                sb_url,
                sb_key,
                receipt.provider,
                receipt.status,
                receipt.job_count,
                receipt.error or ("employer index, closures held; " if receipt.employer_index else "")
                + (f"{receipt.detail_missing} job details unavailable; " if receipt.detail_missing else "")
                + (f"{receipt.detail_cached} saved descriptions retained; {receipt.detail_refresh_deferred} refreshes deferred"
                   if receipt.detail_cached or receipt.detail_refresh_deferred else ""),
                trigger_source,
                post=post, receipt=receipt,
            )
        except Exception as exc:
            message = f"{receipt.provider}: {type(exc).__name__}: {exc}"[:500]
            errors.append(message)
            print(f"[SCRAPE_RUN] receipt write failed: {message}", file=sys.stderr)
    return errors


def draftkings_id(url):
    match = re.match(r"^https://careers[.]draftkings[.]com/jobs/(jr[0-9]+)(?:/|$)", url or "", re.I)
    return match[1].upper() if match else None


def announced_draftkings(base, key):
    """Only acknowledged deliveries can suppress a renamed requisition."""
    result = set()
    offset = 0
    while True:
        response = requests.get(f"{base}/rest/v1/{OUTBOX_TABLE}", headers=sb_headers(key),
                                params={"select": "job_url", "company": "eq.DraftKings",
                                        "discord_message_id": "not.is.null", "delivered_at": "not.is.null",
                                        "limit": 500, "order": "id.asc", "offset": offset}, timeout=30)
        response.raise_for_status()
        rows = response.json()
        if not rows:
            return result
        result.update(filter(None, (draftkings_id(row["job_url"]) for row in rows)))
        offset += len(rows)


def prepare_new(rows, prior, delivered):
    """Keep original discovery times across employer URL edits and separate them from posting dates."""
    existing = {r["url"]: r for r in prior}
    aliases = {}
    for url in sorted(existing):
        req = draftkings_id(url)
        if req:
            aliases.setdefault(req, []).append(url)
    result = []
    for row in rows:
        url = row["url"]
        req = draftkings_id(url) if row["company"] == "DraftKings" else None
        meta = row["source_payload"]
        old = existing.get(url)
        if req:
            meta["requisition_id"] = req
            meta["aliases"] = [link for link in aliases.get(req, []) if link != url]
            if not old and meta["aliases"]:
                old = min((existing[link] for link in meta["aliases"]), key=lambda r: r.get("first_seen_at") or "z")
        if row.get("posted_at"):
            meta.setdefault("date_basis", "employer")
        elif old:
            row["posted_at"] = old.get("posted_at") or old.get("first_seen_at")
            meta["date_basis"] = old.get("date_basis") or "legacy_unknown"
        else:
            row["posted_at"] = now_iso()
            meta["date_basis"] = "discovery"
        if url not in existing and req not in delivered:
            result.append(row)
    return result


def publish_to_supabase(jobs: List[Job], *, confirmed_empty_companies=(), verified_companies=()):
    sb_url, sb_key = sb_required_env()
    grouped: Dict[str, List[Job]] = {company: [] for company in confirmed_empty_companies}
    for job in jobs:
        grouped.setdefault(job.company, []).append(job)

    new_jobs = []
    jobs_published = 0
    for company, company_jobs in grouped.items():
        existing_rows = fetch_existing_jobs(sb_url, sb_key, company)
        existing_urls = {row.get("url") for row in existing_rows if row.get("url")}
        serialized_jobs = [serialize_job(job) for job in company_jobs]
        seen_urls = set()
        deduped = []
        for sj in serialized_jobs:
            if sj["url"] in seen_urls:
                continue
            seen_urls.add(sj["url"])
            deduped.append(sj)
        check_alias = company == "DraftKings" and any(r["url"] not in existing_urls for r in deduped)
        delivered = announced_draftkings(sb_url, sb_key) if check_alias and outbox_enabled() else set()
        fresh = prepare_new(deduped, existing_rows, delivered)
        queue_new_jobs(sb_url, sb_key, fresh)
        incomplete_existing = {job.url for job in company_jobs if job.detail_unavailable and job.url in existing_urls}
        full_rows = []
        listing_rows = []
        for row in deduped:
            if row["url"] in incomplete_existing:
                # PostgREST updates only supplied columns. Preserve the last verified details.
                # posted_at is included since 2026-11-19: by this point an existing row carries its stored
                # date or its first-seen time, and without it these rows (Betway: 26 of 30) kept no date.
                fields = ("company", "url", "title", "is_active", "last_seen_at", "scraped_at", "closed_at", "posted_at")
                listing_rows.append({field: row[field] for field in fields})
            else:
                full_rows.append(row)
        for batch in (full_rows, listing_rows):
            if batch:
                upsert_jobs(sb_url, sb_key, batch)
        jobs_published += len(deduped)
        new_jobs.extend(fresh)
        # Only postings still marked active can newly disappear; rows that are
        # already closed are not sent for deactivation again. A stored row with no
        # is_active value is treated as active, as before.
        active_urls = {row.get("url") for row in existing_rows
                       if row.get("url") and row.get("is_active", True)}
        can_close = company in verified_companies and not any(job.employer_index for job in company_jobs)
        removed_urls = active_urls - seen_urls if can_close else set()
        if removed_urls:
            deactivate_company_jobs(sb_url, sb_key, company, removed_urls)
        print(f"[PUBLISH] upserted {len(deduped)} jobs (deactivated {len(removed_urls)}) for {company}")

    return {"new_jobs": new_jobs, "jobs_published": jobs_published}


# CASINO-HOTEL FILTER 2026-08-10, applied centrally.
# Several "sportsbooks" are casino-hotel groups whose careers feeds return the entire
# property. Measured share of hospitality/operational roles among active rows:
#     Wynn Resorts 38% | Bally's 8% | Caesars 1% | Hard Rock 0% (already filtered)
#     PENN 0% | DraftKings 0% | FanDuel 0%
# The operator wants SPORTSBOOK roles, not cooks, bar & lounge, housekeeping or EVS.
# Applying this once here — rather than editing each provider — keeps the membership list
# and the term list in exactly one place each, so they cannot drift.
# Set <PREFIX>_FILTER=0 (e.g. WYNN_FILTER=0) to ingest every role for that employer.
CASINO_HOTEL_EMPLOYERS = {
    "Hard Rock Bet": "HARD_ROCK_FILTER",
    "Wynn Resorts": "WYNN_FILTER",
    "Bally's Corporation": "BALLYS_FILTER",
    "Caesars": "CAESARS_FILTER",
    "PENN Interactive (ESPN BET / theScore)": "PENN_FILTER",
}


def apply_casino_hotel_filter(company: str, jobs: List[Job]) -> List[Job]:
    env_var = CASINO_HOTEL_EMPLOYERS.get(company)
    if not env_var:
        return jobs
    enabled = filter_enabled(env_var)
    if not enabled:
        print(f"[{company}] role filter DISABLED via {env_var}=0")
        return jobs
    kept = [j for j in jobs if is_corporate_role(j.title, True)]
    skipped = len(jobs) - len(kept)
    if skipped:
        print(f"[{company}] role filter: {len(kept)}/{len(jobs)} kept ({skipped} operational roles skipped)")
    return kept


class _FilteredProvider:
    """Wraps a provider so the casino-hotel filter runs INSIDE the timed call.

    MERGE 2026-08-12. The 2026-08-10 line applied this filter in a serial loop after each
    provider returned; the Codex line replaced that loop with `run_providers`, which times
    and isolates each provider and emits a ProviderReceipt.

    The filter has to sit inside the provider invocation rather than after it, otherwise the
    receipt's job_count reports the raw feed size instead of what we keep — Hard Rock returns
    1,084 rows and we keep ~120, so a receipt claiming 1,084 would make the manifest lie, and
    the manifest is now what /api/health reports.
    """

    def __init__(self, inner):
        self._inner = inner
        self.company = str(getattr(inner, "company", inner.__class__.__name__))

    def scrape(self):
        jobs = self._inner.scrape()
        return apply_casino_hotel_filter(self.company, [] if jobs is None else jobs)


def scrape_all(
    providers=None,
    timeout_seconds: float | None = None,
    *,
    include_receipts: bool = False,
):
    selected = [_FilteredProvider(p) for p in (PROVIDERS if providers is None else providers)]
    result = run_providers(selected, provider_timeout_seconds(timeout_seconds))
    for receipt in result.receipts:
        print(
            f"[{receipt.provider}] {receipt.status.upper()}: "
            f"jobs={receipt.job_count} duration_ms={receipt.duration_ms}"
            + (f" error={receipt.error}" if receipt.error else "")
        )
    return result if include_receipts else result.jobs


def resolve_manifest_path(explicit: str | os.PathLike | None = None) -> Path:
    base_dir = Path(os.environ.get("ABET_BASE_DIR") or Path(__file__).resolve().parents[1])
    configured = explicit or os.environ.get("ABET_JOBS_MANIFEST_PATH")
    path = Path(configured) if configured else Path("data/runtime/latest_scrape_manifest.json")
    if not path.is_absolute():
        path = base_dir / path
    return path.resolve()


def write_manifest_atomic(manifest: dict, path=None) -> Path:
    destination = resolve_manifest_path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    return destination


def _provider_names(receipts, status: str) -> list[str]:
    return [receipt.provider for receipt in receipts if receipt.status == status]


def derive_overall_status(
    receipts,
    database_publish_ok: bool,
    discord_notify_ok: bool | None,
    receipt_write_errors=None,
) -> str:
    if not database_publish_ok or not any(r.status == "success" or getattr(r, "confirmed_empty", False) for r in receipts):
        return "failed"
    # 2026-08-12: "empty" is a VALID outcome, not a degradation. A company with no
    # current openings returns zero rows and that is correct — Chalkboard's board is
    # genuinely empty. Counting it as degraded made overall_status permanently
    # degraded, which would have the watchdog crying wolf every 6 hours forever. A
    # status that is always bad is a status nobody reads, and that is precisely how
    # the original 22-day outage went unnoticed.
    #
    # error and timeout mean the scrape did not work and are still degradations.
    # An unexpected empty (a provider that had jobs yesterday and none today) is a
    # real signal, but it is a DELTA question the manifest cannot answer alone —
    # providers_empty is published so the watchdog can reason about it separately.
    # 2026-11-18: a posting whose description text could not be fetched is still a valid posting
    # (title, link, location); it is saved and announced. Workday refuses description requests from
    # cloud runners, so counting it as a degradation kept this status red for three days while every
    # source passed. detail_missing stays in each provider receipt as the record of what is missing.
    degraded = any(receipt.status in ("error", "timeout") for receipt in receipts)
    # 2026-11-19: a source whose site refused the request ("blocked") keeps its stored jobs. It degrades the
    # run only when its last successful read is too old (or it was never read): see judge_blocked.
    degraded = degraded or any(receipt.status == "blocked" and getattr(receipt, "blocked_stale", True) for receipt in receipts)
    degraded = degraded or discord_notify_ok is False or bool(receipt_write_errors)
    return "degraded" if degraded else "healthy"


def build_manifest(
    *,
    run_id: str,
    started_at_utc: str,
    finished_at_utc: str,
    duration_ms: int,
    trigger_source: str,
    providers_expected: list[str],
    provider_run: ProviderRun,
    jobs_published: int,
    database_publish_ok: bool,
    discord_notify_ok: bool | None,
    receipt_write_errors=None,
) -> dict:
    receipts = provider_run.receipts
    return {
        "schema_version": "abet.jobs.scrape-manifest.v1",
        "run_id": run_id,
        "started_at_utc": started_at_utc,
        "finished_at_utc": finished_at_utc,
        "duration_ms": duration_ms,
        "trigger_source": trigger_source,
        "providers_expected": providers_expected,
        "providers_success": _provider_names(receipts, "success"),
        "providers_empty": _provider_names(receipts, "empty"),
        "providers_error": _provider_names(receipts, "error"),
        "providers_timeout": _provider_names(receipts, "timeout"),
        "providers_blocked": _provider_names(receipts, "blocked"),
        "providers_blocked_stale": [r.provider for r in receipts if r.status == "blocked" and getattr(r, "blocked_stale", True)],
        "jobs_collected": len(provider_run.jobs),
        "jobs_published": jobs_published,
        "database_publish_ok": database_publish_ok,
        "discord_notify_ok": discord_notify_ok,
        "overall_status": derive_overall_status(
            receipts,
            database_publish_ok,
            discord_notify_ok,
            receipt_write_errors,
        ),
        "provider_receipts": [receipt.to_dict() for receipt in receipts],
        "http_diagnostics": diagnostic_summary(),
        "verification_errors": list(receipt_write_errors or []),
    }


def run_scrape_pipeline(
    *,
    providers=None,
    trigger_source: str | None = None,
    timeout_seconds: float | None = None,
    publish_fn=None,
    notify_fn=None,
    receipt_publish_fn=None,
    manifest_path=None,
    last_success_fn=None,
) -> dict:
    selected = list(PROVIDERS if providers is None else providers)
    expected = [str(getattr(provider, "company", provider.__class__.__name__)) for provider in selected]
    source = resolve_trigger_source(trigger_source)
    started_at = utc_iso()
    started_clock = time.monotonic()
    run_id = os.environ.get("ABET_JOBS_RUN_ID") or uuid.uuid4().hex
    detail_providers = [p for p in selected if hasattr(p, "detail_web_base")]
    check_detail_store = bool(detail_providers) and publish_fn is None
    coverage_error = None
    if check_detail_store:
        detail_companies = [p.company for p in detail_providers]
        try:
            db_url, db_key = sb_required_env()
            index = read_workday_detail_index(db_url, sb_headers(db_key), detail_companies)
        except Exception as exc:
            index = {}
            print(f"[WORKDAY_DETAIL] Saved detail index unavailable: {type(exc).__name__}", file=sys.stderr)
        selected = [copy(p) if hasattr(p, "detail_web_base") else p for p in selected]
        for provider in selected:
            if hasattr(provider, "detail_web_base"):
                provider.saved_details = index
    observations = employer.observe("sportsbook")
    provider_run = scrape_all(selected, timeout_seconds, include_receipts=True)
    checks = {}
    for receipt in provider_run.receipts:
        company = receipt.provider
        rows = [job for job in provider_run.jobs if job.company == company]
        complete = receipt.status == "success" or (receipt.status == "empty" and receipt.confirmed_empty)
        checks[company] = employer.verify(
            company, observations, rows, complete and receipt.job_count == len(rows),
            empty=receipt.confirmed_empty, native=company in {"FanDuel","DraftKings","Dabble","Bally's Corporation"},
            listing_only=receipt.employer_index)
    coverage = employer.summary(checks)
    verified = {name for name, check in checks.items() if check["closure_authority"]}
    quarantine = set(coverage["route_review"])
    if quarantine:
        provider_run = ProviderRun(
            [j for j in provider_run.jobs if j.company not in quarantine],
            [replace(r,status="error",error="Employer destination changed",confirmed_empty=False)
             if r.provider in quarantine else r for r in provider_run.receipts])

    database_ok = False
    discord_ok = None
    jobs_published = 0
    new_jobs = []
    confirmed_empty = [r.provider for r in provider_run.receipts if r.status == "empty" and r.confirmed_empty]
    if provider_run.jobs or confirmed_empty:
        try:
            if publish_fn is None:
                publication = publish_to_supabase(provider_run.jobs, confirmed_empty_companies=confirmed_empty,
                                                  verified_companies=verified)
            else:
                publication = publish_fn(provider_run.jobs)
            jobs_published = int(publication["jobs_published"])
            new_jobs = list(publication.get("new_jobs", []))
            database_ok = True
        except Exception as exc:
            print(f"[PUBLISH] database publication failed: {type(exc).__name__}: {exc}", file=sys.stderr)
    else:
        print("[PUBLISH] No valid provider jobs; database publication skipped", file=sys.stderr)

    if database_ok and check_detail_store:
        try:
            db_url, db_key = sb_required_env()
            stored = read_workday_detail_index(db_url, sb_headers(db_key), detail_companies)
            verified_receipts = []
            for receipt in provider_run.receipts:
                if receipt.provider in detail_companies and receipt.status == "success":
                    jobs = {j.url: j for j in provider_run.jobs if j.company == receipt.provider}
                    missing = sum(url not in stored or (j.detail_unavailable and not j.detail_cached)
                                  for url, j in jobs.items())
                    receipt = replace(receipt, detail_missing=missing)
                verified_receipts.append(receipt)
            provider_run = ProviderRun(provider_run.jobs, verified_receipts)
        except Exception as exc:
            coverage_error = "Stored Workday coverage could not be verified: " + type(exc).__name__
    # A blocked source is judged by the age of its last successful read (stored in job_scrape_runs).
    if any(r.status == "blocked" for r in provider_run.receipts):
        blocked = [r.provider for r in provider_run.receipts if r.status == "blocked"]
        try:
            last = (last_success_fn or read_last_success)(blocked)
        except Exception as exc:
            last = {}
            print(f"[BLOCKED] last successful read unavailable: {type(exc).__name__}", file=sys.stderr)
        provider_run = ProviderRun(provider_run.jobs, judge_blocked(provider_run.receipts, last))
        for r in provider_run.receipts:
            if r.status == "blocked":
                print(f"[{r.provider}] BLOCKED: {r.error}" + (" (too old: the run is degraded)" if r.blocked_stale else ""))
    receipt_errors = []
    try:
        writer = receipt_publish_fn or record_provider_receipts
        receipt_errors = list(writer(provider_run.receipts, source) or [])
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"[:500]
        receipt_errors = [message]
        print(f"[SCRAPE_RUN] receipt publication failed: {message}", file=sys.stderr)

    # One sender per module: with the outbox on, this process never posts job messages,
    # even if a webhook is configured here later.
    if database_ok and outbox_enabled():
        print("[DISCORD] job messages are delivered by the sportsbook-deliver workflow; not sending here")
    elif database_ok:
        try:
            discord_ok = (notify_fn or notify_new_jobs)(new_jobs)
        except Exception as exc:
            discord_ok = False
            print(f"[DISCORD] best-effort notification failed: {type(exc).__name__}: {exc}", file=sys.stderr)

    if coverage_error:
        receipt_errors.append(coverage_error)
    finished_at = utc_iso()
    duration_ms = max(0, int(round((time.monotonic() - started_clock) * 1000)))
    manifest = build_manifest(
        run_id=run_id,
        started_at_utc=started_at,
        finished_at_utc=finished_at,
        duration_ms=duration_ms,
        trigger_source=source,
        providers_expected=expected,
        provider_run=provider_run,
        jobs_published=jobs_published,
        database_publish_ok=database_ok,
        discord_notify_ok=discord_ok,
        receipt_write_errors=receipt_errors,
    )
    manifest["employer_verification"] = coverage
    for row in manifest["provider_receipts"]:
        row["employer"] = checks[row["provider"]]
    if coverage["held"] and manifest["overall_status"] == "healthy":
        manifest["overall_status"] = "degraded"
    written_to = write_manifest_atomic(manifest, manifest_path)
    print(f"[MANIFEST] {written_to}")
    return manifest


def main():
    manifest = run_scrape_pipeline()
    print("")
    print(f"[SUMMARY] providers={len(manifest['providers_expected'])}")
    print(f"[SUMMARY] jobs_collected={manifest['jobs_collected']}")
    print(f"[SUMMARY] jobs_published={manifest['jobs_published']}")
    print(f"[SUMMARY] overall_status={manifest['overall_status']}")
    if manifest["overall_status"] == "failed":
        raise RuntimeError("Sportsbook jobs scrape failed; inspect the run manifest.")


if __name__ == "__main__":
    main()
