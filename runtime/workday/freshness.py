"""Preflight for the existing guarded hosted collector. No job or delivery writes."""
from datetime import datetime, timezone
import os
from pathlib import Path
import re

import requests
from runtime.workday.employer_bridge import board_key, checked_at
from runtime.workday.preload_workday import load_catalog, read_bundle, valid_listing

# Sportsbook uses the teams slot for its upstream collection 37 minutes earlier.
SCOPES = {"sports_teams": {"sports_teams", "sportsbook"}, "robotics": {"robotics"}}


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
    refresh = [k for k, v in decisions.items() if v != "fresh"]
    report = [f"### Workday {scope} - {len(refresh)}/{len(decisions)} due at {minutes} min", ""]
    for source, state in decisions.items():
        report.append(f"- {source} - {state}")
    print("\n".join(report))
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as out:
        print("\n".join(report), file=out)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as out:
        print("stale=" + str(bool(refresh)).lower(), file=out)
        print("sources=" + ",".join(refresh), file=out)


if __name__ == "__main__":
    main()
