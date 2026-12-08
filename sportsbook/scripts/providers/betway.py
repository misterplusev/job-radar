from __future__ import annotations

from typing import List

from bs4 import BeautifulSoup

from lib.http import session
from lib.workday_detail_cache import ordered_details
from lib.workday_http import WorkdayHTTP
from lib.text import clean_ws, norm
from providers.base import Job

LIST_API = "https://myhcm.wd3.myworkdayjobs.com/wday/cxs/myhcm/Betway/jobs"
DETAIL_API_BASE = "https://myhcm.wd3.myworkdayjobs.com/wday/cxs/myhcm/Betway"
DETAIL_WEB_BASE = "https://myhcm.wd3.myworkdayjobs.com/en-US/Betway"
PAGE_SIZE = 20


def html_to_text(value: str) -> str:
    if not value:
        return ""
    soup = BeautifulSoup(value, "html.parser")
    return norm(soup.get_text("\n", strip=True))


class BetwayProvider:
    detail_web_base = DETAIL_WEB_BASE
    company = "Betway"

    def scrape(self) -> List[Job]:
        from contextlib import closing
        from lib.complete_listings import full_listings, read_detail
        with closing(session()) as client:
            http = WorkdayHTTP(client.request, source=self.company)
            listings = full_listings(http, LIST_API, PAGE_SIZE)
            jobs = []
            enrich = True
            plan = ordered_details(listings, DETAIL_WEB_BASE, getattr(self, "saved_details", {}))
            for posting, fingerprint, cached, due in plan:
                path = posting["externalPath"]
                detail = read_detail(http, DETAIL_API_BASE + path) if enrich and due else None
                if due and detail is None:
                    enrich = False
                fields = detail or {}
                title = clean_ws(posting.get("title") or fields.get("title") or "")
                if not title:
                    raise ValueError("Betway published a listing without a title")
                text = html_to_text(fields.get("jobDescription") or "")
                jobs.append(Job(company=self.company, title=title, url=DETAIL_WEB_BASE + path,
                                location=clean_ws(fields.get("location") or posting.get("locationsText") or "") or None,
                                description_raw=text, description_clean=text, description=text,
                                posted_at=fields.get("postedOnDate") or fields.get("startDate") or None,
                                detail_unavailable=not bool(text),
                                detail_cached=cached and not bool(text),
                                detail_refresh_deferred=due and not bool(text),
                                workday_listing_signature=fingerprint))
            return jobs
