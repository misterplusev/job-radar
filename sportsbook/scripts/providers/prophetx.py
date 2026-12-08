from __future__ import annotations

from typing import List

from bs4 import BeautifulSoup

from lib.http import session
from lib.text import norm
from providers.base import ConfirmedEmptyJobs, Job


class ProphetXProvider:
    company = "ProphetX"

    def scrape(self) -> List[Job]:
        client = session()
        jobs: List[Job] = []
        url = "https://prophetexchange.pinpointhq.com/postings.json"

        try:
            resp = client.get(url, timeout=60)
            resp.raise_for_status()
            payload = resp.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ValueError("feed has no posting list")
            postings = payload["data"]
            print(f"[ProphetX] Found {len(postings)} postings")
        except Exception as e:
            # 2026-11-19: returning an empty list here recorded a failed request as "empty", not "error".
            raise RuntimeError(f"ProphetX request failed: {type(e).__name__}: {e}") from e

        for posting in postings:
            title = posting.get("title") or ""
            job_url = posting.get("url") or ""
            loc_obj = posting.get("location") or {}
            location = loc_obj.get("name") or posting.get("locationName") or ""
            desc_html = posting.get("description") or ""

            description = ""
            if desc_html:
                soup = BeautifulSoup(desc_html, "html.parser")
                description = norm(soup.get_text("\n", strip=True))

            jobs.append(Job(
                company=self.company,
                title=title,
                url=job_url,
                location=location or None,
                description_raw=description,
                description_clean=description,
                description=description,
                posted_at=None,
                is_active=True,
            ))

        # The whole feed was read. No matching posting means the board is empty for us.
        return jobs if jobs else ConfirmedEmptyJobs()
