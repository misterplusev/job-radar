"""Lever provider — public postings API (no auth).

Endpoint: https://api.lever.co/v0/postings/{slug}?mode=json
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from ..models import Job, clean_ws, now_iso
from .base import Provider, http_get
from ..observations import PartialBoard
from .names import board_company

API = "https://api.lever.co/v0/postings/{slug}?mode=json"


class LeverProvider(Provider):
    source = "lever"

    def __init__(self, slug: str, content: bool = True):
        super().__init__(slug)
        self.content = content

    def fetch(self, run_id: str) -> List[Job]:
        data = http_get(API.format(slug=self.slug)).json()
        if not isinstance(data, list):
            raise ValueError("Lever returned an invalid posting list")
        company = board_company(self.slug)
        jobs: List[Job] = []
        seen_urls, seen_ids = set(), set()
        rejected = 0
        for p in data:
            if not isinstance(p, dict):
                rejected += 1
                continue
            title = clean_ws(p.get("text"))
            url = p.get("hostedUrl") or p.get("applyUrl") or ""
            ident = str(p.get("id") or "").strip()
            if (not title or not isinstance(url, str) or not url.strip()
                    or url in seen_urls or (ident and ident in seen_ids)):
                rejected += 1
                continue
            seen_urls.add(url)
            if ident:
                seen_ids.add(ident)
            loc = clean_ws((p.get("categories") or {}).get("location"))
            if self.content:
                desc = clean_ws(p.get("descriptionPlain") or p.get("description"))
                raw = p.get("description") or ""
                if not desc:
                    # Some employers put the entire posting under lists or additional.
                    from bs4 import BeautifulSoup
                    sections = [str(section.get(field) or "") for section in (p.get("lists") or [])
                                if isinstance(section, dict) for field in ("text", "content")]
                    sections.append(p.get("additionalPlain") or p.get("additional") or "")
                    desc = clean_ws(BeautifulSoup(" ".join(sections), "html.parser").get_text(" ", strip=True))
            else:
                desc, raw = "", ""
            jobs.append(Job(company=company, title=title, url=url, location=loc or None,
                            description=desc, description_raw=raw,
                            description_clean=desc, source=self.source, provider_slug=self.slug,
                            run_id=run_id, remote=("remote" in (loc or "").lower()) or None,
                            posted_at=posted_from_ms(p.get("createdAt")),
                            scraped_at=now_iso()))
        if rejected:
            raise PartialBoard(jobs, [], rejected)
        return jobs


def posted_from_ms(value) -> Optional[str]:
    """Lever gives the posting's creation time in milliseconds. Without a posted date a new job is
    never sent to Discord (the publisher only announces jobs posted in the last 14 days)."""
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc).isoformat(timespec="seconds")
    except (TypeError, ValueError, OverflowError, OSError):
        return None
