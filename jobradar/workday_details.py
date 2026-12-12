"""Read missing text from a specific public requisition without refreshing its listing date."""
from collections import defaultdict
import time

from bs4 import BeautifulSoup
import requests

from .models import clean_ws
from .providers.workday import _BOARDS, _BOARD_NAMES, valid_path
from .workday_http import WorkdayHTTP


def endpoint(job):
    if job.source != "workday" or job.company != _BOARD_NAMES.get(job.provider_slug):
        raise ValueError("unconfigured board")
    host, site = _BOARDS[job.provider_slug]
    prefix = f"https://{host}/{site}"
    if not job.url.startswith(prefix) or not valid_path(job.url[len(prefix):]):
        raise ValueError("unconfigured URL")
    return f"https://{host}/wday/cxs/{job.provider_slug}/{site}" + job.url[len(prefix):]


def body(job, data):
    info = data.get("jobPostingInfo") if isinstance(data,dict) else None
    if not isinstance(info,dict) or not isinstance(info.get("title"),str) or clean_ws(info["title"]) != job.title:
        raise ValueError("title or response mismatch")
    req = str(info.get("jobReqId") or "").strip()
    if not req or not job.url.rstrip("/").endswith("_"+req) or info.get("canApply") is False:
        raise ValueError("requisition mismatch or closed")
    html = info.get("jobDescription")
    if not isinstance(html,str):
        raise ValueError("missing description")
    text = BeautifulSoup(html,"html.parser").get_text("\n",strip=True)
    if not 80 <= len(text) <= 100000 or "\x00" in text:
        raise ValueError("invalid text")
    return text


def enrich(jobs, per_board=40, seconds=90):
    groups = defaultdict(list)
    for job in jobs:
        if job.source == "workday" and not job.description and job.provider_slug in _BOARDS:
            groups[job.provider_slug].append(job)
    stats = {}
    for slug, rows in groups.items():
        receipt = stats[slug] = dict(eligible=len(rows),attempted=0,accepted=0,unavailable=0)
        deadline = time.monotonic()+seconds
        consecutive = 0
        with requests.Session() as session:
            http = WorkdayHTTP(session.request, source="workday-detail:"+slug, deadline=deadline)
            for job in rows[:per_board]:
                if time.monotonic()+1 >= deadline:
                    break
                try:
                    url = endpoint(job)
                    receipt["attempted"] += 1
                    resp = http.request("GET", url, headers={"Accept":"application/json"})
                    job.description = body(job,resp.json())
                    receipt["accepted"] += 1
                    consecutive = 0
                except (RuntimeError, requests.RequestException, ValueError) as exc:
                    status = getattr(getattr(exc,"response",None),"status_code",None)
                    receipt["unavailable"] += 1
                    receipt["last_issue"] = str(status or type(exc).__name__)
                    consecutive += 1
                    # An access refusal or deferred transport ends this host immediately.
                    if consecutive >= 3 or not (status in (404,410) or isinstance(exc,ValueError)):
                        break
        print("[WORKDAY_DETAILS]",slug,receipt,flush=True)
    return stats


def enrich_observed(jobs, url, key):
    """Only verified listings from this run. Do not ask a blocked provider for details."""
    from . import publish
    observed = [j for j in jobs if j.source=="workday" and not j.description]
    results = {}
    for slug,company in _BOARD_NAMES.items():
        rows = [j for j in observed if j.company==company and j.provider_slug==slug]
        if not rows:
            continue
        try:
            reply = publish._get(publish._rest(url,"robotics_jobs"),headers=publish._headers(key),timeout=30,
                                 params={"company":"eq."+company,"ats":"eq.workday","select":"url",
                                         "is_active":"eq.true","description":"not.is.null",
                                         "and":'(description.neq."")',"order":"id.desc","limit":1000})
            reply.raise_for_status()
            saved = {record["url"] for record in reply.json()}
            results.update(enrich([j for j in rows if j.url not in saved]))
        except (requests.RequestException,ValueError,KeyError,TypeError) as exc:
            results[slug] = dict(lookup_deferred=type(exc).__name__)
            print(f"[WORKDAY_DETAILS] {slug} lookup deferred: {type(exc).__name__}",flush=True)
    return results
