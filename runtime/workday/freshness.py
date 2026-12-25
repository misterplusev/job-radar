"""Preflight for the existing guarded hosted collector. No job or delivery writes."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re

import requests
from runtime.workday.employer_bridge import board_key, checked_at
from runtime.workday.preload_workday import load_catalog, read_bundle, valid_listing

# Do not let a club preflight consume a sportsbook host's first scheduled read.
# The audit covers all modules. Sportsbook collects via its employer adapters.
SCOPES = {module: {module} for module in ("sports_teams", "sportsbook", "robotics")}


def evaluate(catalog, bundle, scope, minutes, now):
    if not re.fullmatch(r"[0-9]{1,3}", minutes) or int(minutes) > 180:
        raise ValueError("max_listing_age_minutes must be between 0 and 180")
    limit = int(minutes) * 60
    boards = (bundle or {}).get("boards", {})
    decisions = {}
    for source in catalog:
        if source["module"] not in SCOPES[scope]:
            continue
        key = board_key(source)
        row = boards.get(key)
        status = "missing" if row is None else "invalid"
        if valid_listing(row):
            try:
                stamp = checked_at(row.get("observed_at"), now)
                if stamp <= datetime.fromisoformat(bundle["observed_at"]):
                    age = (now - stamp).total_seconds()
                    status = "fresh" if limit and age <= limit else "refresh"
            except (TypeError, ValueError, KeyError):
                pass
        decisions[source["id"]] = status
    if not decisions:
        raise ValueError("empty scope")
    return decisions


def main():
    scope, minutes = os.environ["WORKDAY_SCOPE"], os.environ["MAX_MINUTES"]
    catalog = load_catalog()
    try:
        bundle = read_bundle(catalog)
    except (requests.RequestException, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"::warning::Unverified Workday inventory ({type(exc).__name__}). Requesting scoped refresh.")
        bundle = None
    decisions = evaluate(catalog, bundle, scope, minutes, datetime.now(timezone.utc))
    from jobradar.workday_cooldown import retry_at
    hosts=json.loads(os.environ.get("WORKDAY_PREFLIGHT_HOSTS","{}"))
    for board in catalog:
        key=board["id"]
        if key in decisions and decisions[key] != "fresh":
            if retry_at(board["host"]) or board["host"] in hosts.get("held", []):
                decisions[key]="deferred_by_employer"
            elif int(minutes)>0 and board["host"] in hosts.get("native", []):
                decisions[key]="regular_reader_only"
    refresh = [k for k, v in decisions.items() if v not in ("fresh","deferred_by_employer","regular_reader_only")]
    report = [f"### Workday {scope} - {len(refresh)}/{len(decisions)} due at {minutes} min", ""]
    for source, state in decisions.items():
        report.append(f"- {source} - {state}")
    print("\n".join(report))
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as out:
        print("\n".join(report), file=out)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as out:
        print("stale=" + str(bool(refresh)).lower(), file=out)
        print("sources=" + ",".join(refresh), file=out)


def audit():
    """Observe the same production input as both preflights without collecting or dispatching."""
    catalog = load_catalog()
    bundle = read_bundle(catalog)
    now = datetime.now(timezone.utc)
    boards = (bundle or {}).get("boards", {})
    rows = []
    for scope, minutes in (("sports_teams", "60"), ("sportsbook", "60"), ("robotics", "150")):
        plan = evaluate(catalog, bundle, scope, minutes, now)
        for row in catalog:
            if row["id"] in plan:
                board = boards.get(board_key(row), {})
                rows.append(dict(id=row["id"], scope=scope, minutes=int(minutes), state=plan[row["id"]],
                                 observed_at=board.get("observed_at"), count=board.get("total")))
    if len({r["id"] for r in rows}) != len(rows) or len(rows) != 19:
        raise ValueError("incomplete audit scope")
    Path("workday-freshness.json").write_text(json.dumps(dict(checked_at=now.isoformat(), boards=rows),
                                                        indent=2), encoding="utf-8")
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as out:
        print("### Supplemental Workday inventory at audit time", file=out)
        print("Cache availability is separate from provider success. Direct observations can still succeed.", file=out)
        for r in rows:
            line = f"- {r['id']} | {r['state']} | {r['observed_at']} | {r['count']}"
            print(line, file=out)
            print(line)


if __name__ == "__main__":
    if os.environ.get("WORKDAY_READ_ONLY_AUDIT") == "1":
        audit()
    else:
        main()
