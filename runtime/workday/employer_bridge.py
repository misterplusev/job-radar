"""Only full, employer-authorised inventories may replace an inaccessible Workday board.

Consumes repository-owned, digest-checked releases. This module does not call Workday,
emit alerts, publish job records, or stamp a retained row as a fresh listing.
"""
import re
from datetime import datetime
from urllib.parse import unquote, urlsplit

TARGETS = frozenset({
    "robotics:autostore", "robotics:rockwellautomation",
    "wd:ambgroup.wd1.myworkdayjobs.com/AMBSE",
    "wd:atlantabravesmlb.wd5.myworkdayjobs.com/AtlantaBraves",
    "wd:my1060wd.wd5.myworkdayjobs.com/Chicago_Cubs_FO",
    "wd:my1060wd.wd5.myworkdayjobs.com/Chicago_Cubs_Seasonal",
    "wd:my1060wd.wd5.myworkdayjobs.com/Marquee_360",
    "wd:my1060wd.wd5.myworkdayjobs.com/Marquee_Development",
    "wd:mariners.wd5.myworkdayjobs.com/Mariners",
    "wd:sterlingmets.wd5.myworkdayjobs.com/Mets",
    "wd:rangersmlb.wd5.myworkdayjobs.com/Rangers",
    "wd:mlse.wd3.myworkdayjobs.com/MLSE",
    "wd:ilitch.wd5.myworkdayjobs.com/Detroit-Tigers",
    "wd:ilitch.wd5.myworkdayjobs.com/Detroit-Red-Wings",
})


def checked_at(value, now):
    when = datetime.fromisoformat(value)
    if when.tzinfo is None or not -60 <= (now - when).total_seconds() <= 10800:
        raise ValueError("out of window")
    return when


def board_key(row):
    return "/".join(row[k] for k in ("host", "tenant", "site"))


def validate_board(source, feed, now):
    if source["id"] not in TARGETS or feed["source"] != source["id"]:
        raise ValueError("unknown board")
    when = checked_at(feed["observed_at"], now)
    if (feed["complete"] is not True or feed["closure_authority"] is not True or
            feed["next_cursor"] is not None or not feed["authorization_ref"].strip()):
        raise ValueError("not an authorised complete listing")
    jobs = feed["jobs"]
    if (not isinstance(jobs, list) or type(feed["total"]) is not int or
            not 0 < len(jobs) == feed["total"] <= 5000):
        raise ValueError("bad coverage")
    rows, paths, ids = [], set(), set()
    prefixes = ("/"+source["site"], urlsplit(source["url"]).path.rstrip("/"))
    for job in jobs:
        url = urlsplit(job["url"])
        base = next((p for p in prefixes if url.path.startswith(p+"/job/")), None)
        if not base:
            raise ValueError("incorrect site or locale")
        external = url.path[len(base):]
        path = unquote(external)
        if (url.scheme != "https" or url.netloc != source["host"] or url.query or url.fragment or
                not path.startswith("/job/") or "?" in path or "#" in path or "\\" in path or "%" in path or
                any(x in ("", ".", "..") for x in path.split("/")[1:])):
            raise ValueError("wrong board or noncanonical link")
        ref = job["requisition_id"]
        if not isinstance(ref, str) or not re.fullmatch(r"[\w.-]{1,96}", ref):
            raise ValueError("invalid requisition")
        if path in paths or ref in ids or not job["title"].strip():
            raise ValueError("duplicate or incomplete listing")
        paths.add(path)
        ids.add(ref)
        rows.append(dict(title=job["title"].strip(), externalPath=external,
                         locationsText=job.get("location") or ""))
    return dict(total=len(rows), jobs=rows, observed_at=when.isoformat(),
                evidence="employer_export", authorization_ref=feed["authorization_ref"])


def augment(original, exports, catalog, now):
    """Fill missing boards only. Never cross sites on a shared Workday host."""
    registered = {row["id"]: row for row in catalog}
    if not TARGETS.issubset(registered):
        raise ValueError("catalog drift")
    keep = dict((original or {}).get("boards", {}))
    report = {}
    for key in sorted(TARGETS):
        row = registered[key]
        dest = board_key(row)
        if dest in keep:
            report[key] = "primary"
            continue
        if key not in exports:
            report[key] = "unavailable"
            continue
        try:
            keep[dest] = validate_board(row, exports[key], now)
        except (ValueError, TypeError, KeyError, AttributeError):
            report[key] = "rejected"
        else:
            report[key] = "employer_verified"
    if "employer_verified" not in report.values():
        return original, report
    missing = sorted(row["id"] for row in catalog if board_key(row) not in keep)
    latest = max(checked_at(b["observed_at"], now) for b in keep.values())
    return dict(schema=1, observed_at=latest.isoformat(), boards=keep, missing_sources=missing), report
