from __future__ import annotations

import re
from typing import List

from lib.http import session
from lib.text import norm
from providers.base import Job


def _clean_html(html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:3000]


class BetRiversProvider:
    company = "BetRivers (Rush Street Interactive)"

    def scrape(self) -> List[Job]:
        client = session()
        url = "https://boards-api.greenhouse.io/v1/boards/rushstreetinteractive/jobs?content=true"
        resp = client.get(url, timeout=60)
        resp.raise_for_status()
        data = resp.json()

        jobs: List[Job] = []
        for j in data.get("jobs", []):
            title = (j.get("title") or "").strip()
            if not title:
                raise ValueError("BetRivers posting missing title")
            absolute_url = (j.get("absolute_url") or "").strip()
            if not absolute_url:
                raise ValueError("BetRivers posting missing absolute_url")
            location = (j.get("location") or {}).get("name") or None
            raw = _clean_html(j.get("content") or "")
            posted_at = j.get("first_published") or j.get("updated_at") or None
            jobs.append(
                Job(
                    company=self.company,
                    title=title,
                    url=absolute_url,
                    location=location,
                    description_raw=raw,
                    description_clean=raw,
                    description=raw,
                    is_active=True,
                    ats="Greenhouse",
                    posted_at=posted_at,
                )
            )
        return jobs
