from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from lib.http import session
from providers.base import Job


def _ms_to_iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


class FliffProvider:
    company = "Fliff"

    def scrape(self) -> List[Job]:
        client = session()
        url = "https://api.lever.co/v0/postings/Fliff?mode=json"
        response = client.get(url, timeout=60)
        response.raise_for_status()

        jobs: List[Job] = []
        for item in response.json():
            text = (item.get("text") or "").strip()
            if not text:
                raise ValueError("Fliff posting missing title")
            hosted_url = (item.get("hostedUrl") or "").strip()
            if not hosted_url:
                raise ValueError("Fliff posting missing hostedUrl")
            location = (item.get("categories") or {}).get("location") or item.get("country") or ""
            desc = item.get("descriptionPlain") or item.get("additionalPlain") or ""
            created_ms = item.get("createdAt")
            posted_at = _ms_to_iso(created_ms) if created_ms else None
            jobs.append(
                Job(
                    company=self.company,
                    title=text,
                    url=hosted_url,
                    location=location or None,
                    description_raw=desc,
                    description_clean=desc,
                    description=desc,
                    is_active=True,
                    posted_at=posted_at,
                )
            )
        return jobs
