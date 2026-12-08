from __future__ import annotations

from contextlib import closing
from typing import List
from bs4 import BeautifulSoup

from lib.complete_listings import full_listings, read_detail
from lib.http import session
from lib.workday_detail_cache import ordered_details
from lib.workday_http import WorkdayHTTP
from lib.text import clean_ws, norm
from providers.base import Job

LIST_API = "https://betmgminc.wd5.myworkdayjobs.com/wday/cxs/betmgminc/BetMGM/jobs"
DETAIL_API_BASE = "https://betmgminc.wd5.myworkdayjobs.com/wday/cxs/betmgminc/BetMGM"
DETAIL_WEB_BASE = "https://betmgminc.wd5.myworkdayjobs.com/en-US/BetMGM"
PAGE_SIZE = 20


def html_to_text(value: str) -> str:
    if not value:
        return ""
    soup = BeautifulSoup(value, "html.parser")
    return norm(soup.get_text("\n", strip=True))


def join_locations(primary: str | None, additional: list | None) -> str | None:
    parts = [clean_ws(primary or "")]
    for item in additional or []:
        cleaned = clean_ws(str(item or ""))
        if cleaned:
            parts.append(cleaned)

    unique = []
    seen = set()
    for part in parts:
        if not part or part in seen:
            continue
        seen.add(part)
        unique.append(part)

    return " | ".join(unique) if unique else None


class BetMGMProvider:
    detail_web_base = DETAIL_WEB_BASE
    company = "BetMGM"

    def scrape(self) -> List[Job]:
        with closing(session()) as client:
            http = WorkdayHTTP(client.request, source=self.company)
            listings = full_listings(http, LIST_API, PAGE_SIZE)
            jobs = []
            enrich = True
            plan = ordered_details(listings, DETAIL_WEB_BASE, getattr(self, "saved_details", {}))
            for posting, fingerprint, cached, due in plan:
                title = clean_ws(posting.get("title") or "")
                path = posting["externalPath"]
                detail = read_detail(http, DETAIL_API_BASE + path) if enrich and due else None
                if due and detail is None:
                    enrich = False
                fields = detail or {}
                title = title or clean_ws(fields.get("title") or "")
                if not title:
                    raise ValueError("Workday listing cannot be identified or filtered without a title")
                location = join_locations(fields.get("location") or posting.get("locationsText"),
                                          fields.get("additionalLocations"))
                description = html_to_text(fields.get("jobDescription") or "")
                start = fields.get("startDate")
                jobs.append(Job(company=self.company, title=title, url=DETAIL_WEB_BASE + path,
                                location=location, description_raw=description, description_clean=description,
                                description=description, posted_at=f"{start}T00:00:00Z" if start else None,
                                detail_unavailable=not bool(description),
                                detail_cached=cached and not bool(description),
                                detail_refresh_deferred=due and not bool(description),
                                workday_listing_signature=fingerprint))
            return jobs
