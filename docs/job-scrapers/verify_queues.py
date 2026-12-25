"""Aggregate-only queue evidence for the manual cloud audit. No scraper imports."""
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler

TABLES = {
    "robotics": ("robotics_job_notifications", "state", "created_at"),
    "tech": ("tech_job_notifications", "state", "created_at"),
    "sports_teams": ("team_job_notifications", "status", "pending_since"),
    "sportsbook": ("sportsbook_job_notifications", "state", "created_at"),
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read(table, params, limit=1):
    # Queue checks use one timestamp and a count. Source checks use bounded run metadata only.
    host = os.environ["SUPABASE_URL"].rstrip("/")
    if host != "https://alxgteasytezekyunyjk.supabase.co":
        raise ValueError("Unexpected database")
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    req = Request(host + "/rest/v1/" + table + "?" + urlencode(dict(params, limit=limit)),
                  headers={"apikey": key, "Authorization": "Bearer " + key, "Prefer": "count=exact"})
    with build_opener(NoRedirect()).open(req, timeout=20) as resp:
        count = int(resp.headers["Content-Range"].split("/")[-1])
        rows = json.load(resp)
    if count < 0 or len(rows) != min(count, limit):
        raise ValueError("Unconfirmed count")
    return count, rows


def inspect(feed, now, fetch=read):
    table, state, clock = TABLES[feed]
    pending, rows = fetch(table, {state: "eq.pending", "select": clock, "order": clock + ".asc.nullsfirst"})
    warnings = []
    age = None
    if pending:
        stamp = rows[0].get(clock)
        if not stamp:
            warnings.append("unknown_pending_age")
        else:
            age = int((now - datetime.fromisoformat(stamp.replace("Z", "+00:00"))).total_seconds())
            if age < -60:
                warnings.append("future_queue_time")
            elif age >= 12 * 3600:
                warnings.append("pending_at_least_one_cycle")
    recent = {state: "eq.delivered", "select": "delivered_at",
              "delivered_at": "gte." + (now - timedelta(hours=24)).isoformat()}
    missing, _ = fetch(table, {**recent, "or": '(discord_message_id.is.null,discord_message_id.eq."")'})
    if missing:
        warnings.append("missing_discord_ack")
    return {"pending": pending, "oldest_pending_seconds": age, "unacknowledged_24h": missing, "warnings": warnings}


def source_window(module, now, fetch=read):
    """Keep a count-based comparison distinct from an exact scheduled run receipt."""
    n = module["expected_sources"]
    table = module["runs_table"]
    stamp = "started_at" if module["id"] == "sportsbook" else "created_at"
    batch_key = {"sportsbook":"metadata->>run_id", "sports_teams":"run_id"}.get(module["id"])
    extra = ("," + batch_key) if batch_key else ""
    _, rows = fetch(table, {"select": "provider,status,job_count," + stamp + extra, "order": "id.desc"}, 2*n)
    latest = rows[:n]
    warnings = []
    if batch_key:
        runs = {str(r.get("run_id") or "").strip() for r in latest}
        if len(runs) != 1 or "" in runs or (len(rows) > n and str(rows[n].get("run_id")) in runs):
            warnings.append("unconfirmed_provider_run_id")
    if len({str(row["provider"] or "").strip().casefold() for row in latest if str(row["provider"] or "").strip()}) != n:
        warnings.append("provider_window_incomplete")
    times = [datetime.fromisoformat(row[stamp].replace("Z","+00:00")) for row in latest]
    if not times or max(times)>now+timedelta(minutes=1) or now-max(times) > timedelta(hours=13) or max(times)-min(times) > timedelta(hours=1):
        warnings.append("stale_or_mixed_provider_window")

    def empty(batch):
        return {r["provider"] for r in batch if r["status"] in ("empty","success") and r["job_count"] == 0}
    repeated = sorted(empty(latest) & empty(rows[n:]))
    failed = sorted(r["provider"] for r in latest if r["status"] not in ("success", "empty"))
    if failed:
        warnings.append("unverified_sources")
    if repeated and module["id"] in ("robotics", "tech", "sports_teams"):
        warnings.append("check_empty_employer_board_for_move")
    return {"latest_receipt_time":max(times).isoformat() if times else None,"latest_rows":len(latest), "failed":failed, "repeated_empty":repeated, "warnings":warnings}


def published_observation(module, now, fetch=read):
    """Most recent observation stored on an active row. Not a clock for workflow completion."""
    _, rows = fetch(module["jobs_table"], {"is_active":"eq.true", "select":"last_seen_at",
                          "last_seen_at":"not.is.null", "order":"last_seen_at.desc"}, 1)
    if not rows:
        return None
    observed = datetime.fromisoformat(rows[0]["last_seen_at"].replace("Z", "+00:00"))
    if observed > now + timedelta(minutes=1):
        raise ValueError("Future job observation")
    return observed.isoformat()


def coverage(module, now, fetch=read):
    """Aggregate reads only. Overlapping counts must never be added together."""
    table = module["jobs_table"]
    active = {"is_active":"eq.true", "select":"id"}
    result = {}
    for field, filters in [
        ("active", {}),
        ("blank", {"or":'(description.is.null,description.eq."")'}),
        ("unconfirmed_24h", {"or":"(last_seen_at.is.null,last_seen_at.lt." +
                            (now-timedelta(hours=24)).isoformat()+")"}),
    ]:
        count, _ = fetch(table, {**active, **filters})
        result[field] = count
    if max(result["blank"], result["unconfirmed_24h"]) > result["active"]:
        raise ValueError("inconsistent coverage counts")
    return result


def retention(feed, now, fetch=read):
    """A falling active-blank count is ambiguous without the database retention receipts."""
    if feed not in ("robotics", "tech"):
        raise ValueError("no unseen rule for this feed")
    count, rows = fetch("job_system_log", {
        "source": "eq." + feed,
        "logged_at": "gte." + (now - timedelta(hours=24)).isoformat(),
        "select": "logged_at,unseen:detail->retention->>" + feed + "_jobs_closed_unseen",
        "order": "logged_at.desc",
    }, 100)
    if not count or count != len(rows) or any(not str(r.get("unseen")).isdigit() for r in rows):
        raise ValueError("incomplete retention receipts")
    return {"receipts": count, "closed_unseen_24h": sum(int(r["unseen"]) for r in rows)}


def main(report_only=False):
    report = {}
    registry = json.loads(Path(__file__).with_name("scrapers.json").read_text(encoding="utf-8"))
    modules = {m["id"]: m for m in registry["modules"]}
    for feed in TABLES:
        now = datetime.now(timezone.utc)
        try:
            result = inspect(feed, now)
        except Exception as exc:
            result = {"warnings": ["queue_read_failed:" + type(exc).__name__]}
        try:
            source = source_window(modules[feed], now)
        except Exception as exc:
            source = {"warnings": ["provider_read_failed:" + type(exc).__name__]}
        try:
            result["last_published_observation"] = published_observation(modules[feed], now)
        except Exception as exc:
            result["warnings"].append("published_observation_failed:" + type(exc).__name__)
        try:
            quality = coverage(modules[feed], now)
        except Exception as exc:
            quality = {}
            result["warnings"].append("coverage_read_failed:" + type(exc).__name__)
        if feed in ("robotics", "tech"):
            try:
                result["retention"] = retention(feed, now)
            except Exception as exc:
                result["warnings"].append("retention_read_failed:" + type(exc).__name__)
        report[feed] = dict(result, source_window=source, coverage=quality, checked_at=now.isoformat())
        print(feed, json.dumps(report[feed]))
    Path("jobs-queue-health.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if report_only: return 0
    return int(any(r["warnings"] or r["source_window"]["warnings"] for r in report.values()))


if __name__ == "__main__":
    import argparse
    args=argparse.ArgumentParser()
    args.add_argument("--report-only",action="store_true")
    raise SystemExit(main(args.parse_args().report_only))
