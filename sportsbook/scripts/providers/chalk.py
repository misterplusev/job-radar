"""Chalkboard links to the chalkboard Ashby tenant from its official careers link."""
from contextlib import closing
from urllib.parse import urlsplit
from uuid import UUID

from bs4 import BeautifulSoup
from lib.http import session
from lib.text import norm
from providers.base import ConfirmedEmptyJobs, Job

FEED = "https://api.ashbyhq.com/posting-api/job-board/chalkboard"


class ChalkProvider:
    company = "Chalkboard"

    def scrape(self):
        with closing(session()) as client:
            reply = client.get(FEED, timeout=(6, 20), allow_redirects=False)
            reply.raise_for_status()
            data = reply.json()
        if reply.status_code != 200 or not isinstance(data, dict) or data.get("errors") or not data.get("apiVersion") or not isinstance(data.get("jobs"), list):
            raise ValueError("Chalkboard did not return a valid public Ashby job list")
        if not data["jobs"]:
            return ConfirmedEmptyJobs()
        jobs = {}
        for row in data["jobs"]:
            url = row["jobUrl"]
            parsed = urlsplit(url)
            parts = parsed.path.strip("/").split("/")
            if parsed.scheme != "https" or parsed.netloc != "jobs.ashbyhq.com" or len(parts) != 2 or parts[0] != "chalkboard" or parsed.query or parsed.fragment:
                raise ValueError("Chalkboard job URL belongs to another board")
            key = str(UUID(parts[1]))
            title = row["title"].strip()
            if not title or key in jobs:
                raise ValueError("Missing or duplicated Chalkboard posting")
            text = norm(row.get("descriptionPlain") or BeautifulSoup(row.get("descriptionHtml") or "", "html.parser").get_text("\n", strip=True))
            location = ", ".join(dict.fromkeys(x for x in (row.get("location"), row.get("team")) if x))
            jobs[key] = Job(company=self.company, title=title, url=url, location=location or None,
                            description_raw=text, description_clean=text, description=text, posted_at=row.get("publishedAt"),
                            detail_unavailable=not bool(text))
        return list(jobs.values())
