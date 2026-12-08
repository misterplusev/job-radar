"""Independent listing published by the job-search component on careers.hardrock.com/jobs."""
from urllib.parse import urlsplit
from lib.text import clean_ws
from providers.base import Job

ENDPOINT = "https://careers.hardrock.com/graphql/execute.json/shrss/getAllJobDetailsList"
HOST = "seminolehardrock.wd503.myworkdayjobs.com"
BOARD = "/seminolehardrockcareers/job/"


def _canonical_url(value):
    parts = urlsplit(value or "")
    if parts.scheme != "https" or parts.netloc.lower() != HOST or parts.query or parts.fragment:
        raise ValueError("Unrecognized application URL on the employer index")
    path = parts.path.removeprefix("/en-US")
    if not path.startswith(BOARD) or "\\" in path or any(p in (".", "..") for p in path.split("/")):
        raise ValueError("Unrecognized Workday path on the employer index")
    return f"https://{HOST}/en-US{path}"


def employer_index(client, relevant):
    reply = client.get(ENDPOINT, timeout=(4, 12), allow_redirects=False)
    reply.raise_for_status()
    if reply.status_code != 200:
        raise ValueError(f"Unexpected employer index HTTP {reply.status_code}")
    payload = reply.json()
    if not isinstance(payload, dict) or payload.get("errors"):
        raise ValueError("Invalid Hard Rock employer index")
    items = payload.get("data", {}).get("jobsList", {}).get("items")
    if not isinstance(items, list) or not 0 < len(items) <= 5000:
        raise ValueError("Invalid or empty Hard Rock employer index")
    jobs = {}
    for row in items:
        if not isinstance(row, dict) or not isinstance(row.get("jobTitle"), str) or not row["jobTitle"].strip():
            raise ValueError("Employer index contains an unidentified role")
        title = clean_ws(row["jobTitle"])
        if not relevant(title):
            continue
        raw_url = row.get("jobPortalUrl")
        if urlsplit(raw_url or "").hostname == "seminole-employ.pryme.cloud":
            # The existing provider covers the Seminole Hard Rock Workday board only.
            continue
        url = _canonical_url(raw_url)
        location = ", ".join(str(row[key]).strip() for key in ("jobLocationCity", "jobLocationState", "jobLocationCountry") if row.get(key))
        if url in jobs:
            if jobs[url].title != title:
                raise ValueError("Conflicting titles for the same employer application URL")
            continue
        jobs[url] = Job(company="Hard Rock Bet", title=title, url=url, location=location or None,
                        description="", description_raw="", description_clean="",
                        detail_unavailable=True, employer_index=True)
    if not jobs:
        raise ValueError("No eligible jobs verified on the public employer index")
    print(f"[HARDROCK_EMPLOYER_INDEX] items={len(items)} eligible_unique={len(jobs)} closure_evidence=false")
    return list(jobs.values())
