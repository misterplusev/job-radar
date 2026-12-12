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


def read(table, params):
    # Only one timestamp and an exact count. Never request the message, URL, ID or payload.
    host = os.environ["SUPABASE_URL"].rstrip("/")
    if host != "https://alxgteasytezekyunyjk.supabase.co":
        raise ValueError("Unexpected database")
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    req = Request(host + "/rest/v1/" + table + "?" + urlencode(dict(params, limit=1)),
                  headers={"apikey": key, "Authorization": "Bearer " + key, "Prefer": "count=exact"})
    with build_opener(NoRedirect()).open(req, timeout=20) as resp:
        count = int(resp.headers["Content-Range"].split("/")[-1])
        rows = json.load(resp)
    if count < 0 or len(rows) != min(count, 1):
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


def main():
    report = {}
    for feed in TABLES:
        now = datetime.now(timezone.utc)
        try:
            result = inspect(feed, now)
        except Exception as exc:
            result = {"warnings": ["queue_read_failed:" + type(exc).__name__]}
        report[feed] = dict(result, checked_at=now.isoformat())
        print(feed, json.dumps(report[feed]))
    Path("jobs-queue-health.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return int(any(r["warnings"] for r in report.values()))


if __name__ == "__main__":
    raise SystemExit(main())
