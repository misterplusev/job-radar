from __future__ import annotations

import os
import re
import html as _html
from typing import List
from datetime import datetime

import requests

from lib.http import session
from lib.text import clean_ws, norm
from providers.base import ConfirmedEmptyJobs, Job

LIST_API = "https://boards-api.greenhouse.io/v1/boards/kalshi/jobs?content=true"


class KalshiProvider:
    company = "Kalshi"

    def scrape(self) -> List[Job]:
        client = session()
        jobs: List[Job] = []

        try:
            response = client.get(LIST_API, timeout=60)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
                raise ValueError("feed has no posting list")
            postings = payload["jobs"]
            print(f"[Kalshi] Found {len(postings)} postings")
        except Exception as e:
            # 2026-11-19: returning an empty list here recorded a failed request as "empty", not "error".
            raise RuntimeError(f"Kalshi list request failed: {type(e).__name__}: {e}") from e

        for posting in postings:
            title = posting.get("title") or ""
            location = posting.get("location", {}).get("name") or ""
            url = posting.get("absolute_url") or ""
            posted_at = posting.get("first_published") or None

            # DESCRIPTION FIX 2026-08-10: this used to GET the HTML detail page and dig
            # for `.job-description` with BeautifulSoup. Greenhouse's markup no longer matches
            # those selectors, so every row silently ended up with description = "" and the
            # board showed "(no description)". `?content=true` on the board API returns the
            # body directly — verified live: Kalshi 7,648 / Kambi 5,895 / Rebet 3,778 chars.
            raw = posting.get("content") or ""
            description = norm(_html.unescape(re.sub(r"<[^>]+>", " ", _html.unescape(raw))))

            jobs.append(Job(
                company=self.company,
                title=title,
                url=url,
                location=location,
                description_raw=description,
                description_clean=description,
                description=description,
                posted_at=posted_at,
                is_active=True,
            ))

        # The whole feed was read. No matching posting means the board is empty for us.
        return jobs if jobs else ConfirmedEmptyJobs()
