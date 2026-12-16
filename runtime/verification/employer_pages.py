"""Hosted, bounded check of employer-controlled career landing pages. No third-party requests."""
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

PAGES = {
    "AutoStore": "https://www.autostoresystem.com/careers",
    "Rockwell": "https://www.rockwellautomation.com/en-us/careers.html",
    "Rockwell jobs": "https://www.rockwellautomation.com/en-us/careers/view-jobs.html",
    "AMB": "https://www.atlantafalcons.com/",
    "Chicago": "https://www.mlb.com/cubs/team/jobs",
    "Mets": "https://www.mlb.com/mets/team/jobs",
    "Mariners": "https://www.mlb.com/mariners/team/job-opportunities",
    "Rangers": "https://www.mlb.com/rangers/team/jobs",
    "Tigers": "https://www.mlb.com/tigers/team/job-opportunities",
    "Pirates": "https://www.mlb.com/pirates/team/jobs",
    "MLSE": "https://www.mlse.com/our-company/join-our-team",
    "Detroit": "https://careersatilitchcompanies.com/en-us",
    "Red Wings": "https://www.nhl.com/redwings/",
}


def clean_link(base, href):
    address = urlsplit(urljoin(base, href))
    if address.scheme != "https" or not address.hostname:
        return ""
    path = address.path[:220]
    if not re.fullmatch(r"[A-Za-z0-9_%/.,+-]*",path):
        return ""
    return "https://" + address.hostname + path


def inspect(url, stopped):
    host = urlsplit(url).hostname
    if host in stopped:
        return {"status": "deferred"}
    with requests.get(url, timeout=(5,12), allow_redirects=False, stream=True,
                      headers={"User-Agent":"ABET-TeamsJobs/1.0 (+https://abet-dashboard.vercel.app)"}) as response:
        result = {"status":response.status_code}
        if response.status_code in (403,429) or response.headers.get("cf-mitigated") == "challenge":
            stopped.add(host)
            return result
        if response.is_redirect:
            result["location"] = clean_link(url, response.headers["Location"])
            return result
        if response.status_code != 200:
            return result
        content = bytearray()
        for block in response.iter_content(chunk_size=65536):
            content.extend(block)
            if len(content)>4000000:
                return {"status":"size_limit"}
        html = content.decode("utf-8",errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    links = set()
    for element in soup.select("a[href], iframe[src]"):
        target=clean_link(url,element.get("href") or element.get("src") or "")
        if target and re.search("myworkday|career|jobboard|job-opportun|teamworkonline|/jobs/|recruit|employment|ukg[.]net|join-our-team",target,re.I):
            links.add(target)
    embedded = set(re.findall(r"https://[a-zA-Z0-9.-]+(?:myworkdayjobs[.]com|rec[.]pro[.]ukg[.]net)/[a-zA-Z0-9_/-]+",html.replace(chr(92)+"/","/")))
    result.update(links=sorted(links | embedded)[:24],
                  job_posting_markers=len(re.findall(r'"JobPosting"',html,re.I)),
                  unique_detail_links=len(set(re.findall(r'/(?:job/|OpportunityDetail[?]opportunityId=)[a-zA-Z0-9_/-]+',html,re.I))))
    return result


if __name__ == "__main__":
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("hosted only")
    stopped = set()
    evidence = []
    for employer, url in PAGES.items():
        try:
            item = inspect(url, stopped)
        except Exception as exc:
            item = {"status": type(exc).__name__}
        row = dict(employer=employer, url=url, **item)
        print(json.dumps(row),flush=True)
        evidence.append(row)
        time.sleep(1)
    Path("employer-pages.json").write_text(json.dumps(evidence,indent=2))
