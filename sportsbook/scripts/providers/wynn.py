from __future__ import annotations

import re
from typing import List

from lib.http import session
from providers.base import Job
from providers._role_filter import filter_enabled, is_corporate_role

# WYNN FILTER 2026-08-10. Wynn Resorts is a casino-hotel: measured 38% of its 141 active
# rows were hospitality (chefs, spa/salon, beverage, baggage, bus persons). Same treatment
# as Hard Rock, same shared term list. WYNN_FILTER=0 ingests every role.
_FILTER_ENABLED = filter_enabled("WYNN_FILTER")


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)


def _build_url(posting_id: str) -> str:
    return f"https://jobs.smartrecruiters.com/WynnResorts/{posting_id}"


class WynnProvider:
    def __init__(self):
        self.company = "Wynn Resorts"

    def scrape(self) -> List[Job]:
        _skipped = 0
        client = session()
        base = "https://api.smartrecruiters.com/v1/companies/WynnResorts/postings"
        all_postings = []
        offset = 0
        limit = 100

        while True:
            resp = client.get(f"{base}?limit={limit}&offset={offset}", timeout=30)
            resp.raise_for_status()
            data = resp.json()
            items = data.get("content") or []
            all_postings.extend(items)
            total = data.get("totalFound", 0)
            offset += limit
            if offset >= total or not items:
                break
        if len(all_postings) < total:
            raise RuntimeError(f"Wynn listing ended before the advertised total ({len(all_postings)}/{total})")

        result: list[Job] = []
        for item in all_postings:
            title = (item.get("name") or "").strip()
            if not title:
                continue
            posting_id = item.get("id") or ""
            if not posting_id:
                continue
            apply_url = _build_url(posting_id)

            loc_obj = item.get("location") or {}
            location = loc_obj.get("fullLocation") or loc_obj.get("city") or ""

            industry = (item.get("industry") or {}).get("label") or ""
            dept = (item.get("department") or {}).get("label") or ""
            emp_type = (item.get("typeOfEmployment") or {}).get("label") or ""
            exp_level = (item.get("experienceLevel") or {}).get("label") or ""

            desc_parts = [industry, dept, emp_type, exp_level]
            desc = " | ".join(p for p in desc_parts if p)
            posted_at = item.get("publicationDate") or None

            if not is_corporate_role(title, _FILTER_ENABLED):
                _skipped += 1
                continue
            result.append(
                Job(
                    company=self.company,
                    title=title,
                    url=apply_url,
                    location=location or None,
                    description_raw=desc,
                    description_clean=desc,
                    description=desc,
                    is_active=True,
                    posted_at=posted_at,
                )
            )

        return result
