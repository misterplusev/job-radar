"""Alert policy for the robotics collector. Coverage is independent of publication."""
from __future__ import annotations

import re

import requests


GOOD = frozenset(("success", "ok", "empty_confirmed"))


def affected(manifest):
    return {row["provider"] for row in manifest["providers"] if row["status"] not in GOOD}


def published_partial(manifest):
    """Only the existing 75% production threshold plus complete write receipts can qualify."""
    rows = manifest.get("providers") or []
    pub = manifest.get("publish") or {}
    if (manifest.get("module") != "robotics" or manifest.get("status") != "degraded"
            or not rows or manifest.get("expected_providers") != len(rows)
            or len({r.get("provider") for r in rows}) != len(rows)
            or any(not r.get("provider") or "telemetry_error" in r for r in rows)
            or pub.get("error") or not isinstance(pub.get("upserted"), int) or pub["upserted"] <= 0
            or not isinstance(pub.get("delivered"), int) or pub["delivered"] < 0):
        return False
    ok = sum(r.get("status") in GOOD and r.get("complete") is True for r in rows)
    return 4 * ok >= 3 * len(rows) and bool(affected(manifest))


def prior_failures(rows, names):
    """Reject mixed or incomplete history. The next collection stores its receipts after ingest."""
    if not rows:
        return set()
    if (len(rows) != len(names) or {r["source"] for r in rows} != names
            or len({r["run_id"] for r in rows}) != 1 or not rows[0]["run_id"]):
        return None
    return {r["source"] for r in rows if r["collection"] not in ("success", "empty")}


def notify_partial(manifest, url_base, key):
    """No channel-wide mentions. Never send a second job or change a job's state."""
    from . import publish
    if not published_partial(manifest):
        raise ValueError("Missing successful robotics publication")
    down = affected(manifest)
    names = {p["provider"] for p in manifest["providers"]}
    if not publish.DISCORD_WEBHOOK_JOBS:
        return "no_webhook"
    try:
        response = publish._get(
            publish._rest(url_base, "job_employer_evidence"), headers=publish._headers(key),
            params={"select": "run_id,source,collection", "feed": "eq.robotics",
                    "order": "recorded_at.desc,source.asc", "limit": len(names)},
            timeout=12, allow_redirects=False)
        if response.status_code not in (200, 206):
            return "history_unavailable"
        previous = prior_failures(response.json(), names)
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        return "history_unavailable"
    if previous is None:
        return "history_incomplete"
    if previous == down:
        return "unchanged"
    # Only configured labels and counts may reach the channel. No upstream error text.
    labels = ", ".join(re.sub(r"[^a-zA-Z0-9_.:-]", "_", label) for label in sorted(down))
    total = len(names)
    embed = {
        "title": "Robotics jobs published with partial coverage",
        "description": (f"{total-len(down)} of {total} sources completed. "
                        f"{manifest['publish']['upserted']:,} listings refreshed.\n"
                        f"Unavailable or incomplete sources: {labels[:1200]}\n"
                        "Missing listings from those sources remain unconfirmed."),
        "color": 0xD99D27, "footer": {"text": publish.MODULE["footer"]},
        "timestamp": publish.now_iso(),
    }
    try:
        result = requests.post(publish.DISCORD_WEBHOOK_JOBS, json={
            "embeds": [embed], "allowed_mentions": {"parse": []}},
            timeout=12, allow_redirects=False)
        return "changed" if 200 <= result.status_code < 300 else "notice_failed"
    except requests.RequestException:
        return "notice_failed"
