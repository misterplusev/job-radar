"""Read the complete official listing before spending the source budget on descriptions."""
import os
from urllib.parse import urlsplit

from requests import RequestException

from lib.workday_identity import canonical_path
from lib.workday_http import WorkdayChallenge, WorkdayDeferred


def full_listings(http, endpoint, page_size):
    if os.environ.get("WORKDAY_LISTINGS_FILE") or os.environ.get("WORKDAY_LISTINGS_ENABLED") == "1":
        from lib.workday_snapshot import board as snapshot_board
        parsed = urlsplit(endpoint)
        parts = parsed.path.strip("/").split("/")
        if len(parts) == 5 and parts[:2] == ["wday", "cxs"] and parts[-1] == "jobs":
            cached = snapshot_board(parsed.netloc, parts[2], parts[3])
            if cached is not None:
                return cached[1]
    rows = []
    paths = set()
    total = None
    while total is None or len(rows) < total:
        response = http.request("POST", endpoint, json={"limit": page_size, "offset": len(rows)}, timeout=60)
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("jobPostings"), list):
            raise ValueError("Missing Workday jobPostings")
        reported = payload.get("total")
        if type(reported) is not int or reported < 0 or reported > 5000:
            raise ValueError("Invalid Workday total")
        if total is None:
            total = reported
        elif reported not in (0, total):
            # Workday can return zero instead of repeating the total after page one.
            raise ValueError("Workday total changed during pagination")
        page = payload["jobPostings"]
        if (not page and len(rows) < total) or len(page) > page_size or len(rows) + len(page) > total:
            raise ValueError("Workday page count does not match advertised total")
        for posting in page:
            path = posting.get("externalPath") if isinstance(posting, dict) else None
            if not canonical_path(path) or canonical_path(path) in paths:
                raise ValueError("Missing, invalid or repeated Workday job URL")
            parsed = urlsplit(path)
            if parsed.query or parsed.fragment or "\\" in path or any(p in (".", "..") for p in path.split("/")):
                raise ValueError("Invalid Workday job path")
            paths.add(canonical_path(path))
            rows.append(posting)
    print(f"[WORKDAY_LISTING] {len(rows)} unique URLs of {total} advertised")
    return rows


def read_detail(http, url):
    """A transport failure ends enrichment for the source but leaves a validated listing intact."""
    try:
        data = http.request("GET", url, timeout=60).json()
    except (WorkdayChallenge, WorkdayDeferred, RequestException) as exc:
        print(f"[WORKDAY_DETAIL] ending enrichment after {type(exc).__name__}")
        return None
    detail = data.get("jobPostingInfo") if isinstance(data, dict) else None
    if not isinstance(detail, dict) or not detail:
        raise ValueError("Malformed Workday jobPostingInfo")
    return detail
