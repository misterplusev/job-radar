from __future__ import annotations

from typing import List

from lib.http import session
from lib.text import clean_ws, norm
from providers.base import ConfirmedEmptyJobs, Job

JOBS_JSON = "https://careers.dabble.com/jobs.json"


class DabbleProvider:
    company = "Dabble"

    def scrape(self) -> List[Job]:
        client = session()
        jobs: List[Job] = []

        try:
            response = client.get(JOBS_JSON, timeout=60)
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                raise ValueError("feed has no posting list")
            items = data["items"]
            print(f"[Dabble] Found {len(items)} postings")
        except Exception as e:
            # 2026-11-19: returning an empty list here recorded a failed request as "empty", not "error".
            raise RuntimeError(f"Dabble JSON feed failed: {type(e).__name__}: {e}") from e

        for item in items:
            title = item.get("title") or ""
            url = item.get("url") or ""
            posted_at = item.get("date_published") or None

            job_posting = item.get("_jobposting") or {}
            locations = job_posting.get("jobLocation") or []
            location_parts = []
            for loc in locations:
                addr = loc.get("address") or {}
                city = addr.get("addressLocality") or ""
                country = addr.get("addressCountry") or ""
                parts = [p for p in [city, country] if p]
                if parts:
                    location_parts.append(", ".join(parts))
            location = "; ".join(location_parts) if location_parts else None

            description = job_posting.get("description") or ""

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
