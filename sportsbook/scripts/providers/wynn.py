from __future__ import annotations

import re
import time
import requests
from bs4 import BeautifulSoup
from typing import List

from lib.http import session
from providers.base import Job
from providers._role_filter import filter_enabled, is_corporate_role

# WYNN FILTER 2026-08-10. Wynn Resorts is a casino-hotel: measured 38% of its 141 active
# rows were hospitality (chefs, spa/salon, beverage, baggage, bus persons). Same treatment
# as Hard Rock, same shared term list. WYNN_FILTER=0 ingests every role.
_FILTER_ENABLED = filter_enabled("WYNN_FILTER")


def description(item, detail):
    if (not isinstance(detail,dict) or detail.get("id") != item["id"]
            or detail.get("name") != item["name"] or detail.get("active") is False
            or (item.get("uuid") and detail.get("uuid") != item["uuid"])):
        raise ValueError("SmartRecruiters posting mismatch")
    sections = (detail.get("jobAd") or {}).get("sections") or {}
    parts = []
    for key in ("jobDescription", "qualifications", "additionalInformation"):
        value = (sections.get(key) or {}).get("text") or ""
        if not isinstance(value, str):
            raise ValueError("Unexpected job text")
        text = BeautifulSoup(value,"html.parser").get_text(" ",strip=True)
        if key == "jobDescription" and not text:
            raise ValueError("Role description unavailable")
        if text:
            parts.append(text)
    return "\n".join(parts)


def _build_url(posting_id: str) -> str:
    return f"https://jobs.smartrecruiters.com/WynnResorts/{posting_id}"


class WynnProvider:
    def __init__(self):
        self.company = "Wynn Resorts"

    def scrape(self) -> List[Job]:
        with session() as client:
            return self.collect(client)

    def collect(self,client):
        _skipped = 0
        seen = set()
        total = None
        base = "https://api.smartrecruiters.com/v1/companies/WynnResorts/postings"
        all_postings = []
        offset = 0
        limit = 100

        for _ in range(30):
            resp = client.get(f"{base}?limit={limit}&offset={offset}", timeout=30)
            resp.raise_for_status()
            data = resp.json()
            items = data.get("content")
            count = data.get("totalFound")
            if (type(count) is not int or count<0 or not isinstance(items,list)
                    or (total is not None and total!=count) or data.get("offset")!=offset):
                raise ValueError("Missing or inconsistent SmartRecruiters result count")
            total=count
            for item in items:
                ident = item.get("id")
                if (not isinstance(ident,str) or not re.fullmatch(r"[a-zA-Z0-9_-]+",ident)
                        or ident in seen or not (item.get("name") or "").strip()):
                    raise ValueError("Invalid or repeated Wynn posting")
                seen.add(ident)
            all_postings.extend(items)
            offset += len(items)
            if offset==total:
                break
            if not items or offset>total:
                raise ValueError("Incomplete Wynn posting page")
        else:
            raise ValueError("Wynn page budget exhausted")

        deadline = time.monotonic()+60
        available = True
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

            posted_at = item.get("releasedDate") or item.get("publicationDate") or None
            if not is_corporate_role(title, _FILTER_ENABLED):
                _skipped += 1
                continue
            desc = ""
            if available and len(result)<60 and time.monotonic()+9<deadline:
                time.sleep(0.3)
                try:
                    detail = client.get(base+"/"+posting_id, timeout=8,allow_redirects=False)
                    detail.raise_for_status()
                    if detail.status_code != 200:
                        raise RuntimeError("Unexpected redirect")
                    desc = description(item,detail.json())
                except (requests.RequestException,RuntimeError,ValueError,TypeError,AttributeError) as exc:
                    print("[Wynn] detail deferred:",type(exc).__name__,flush=True)
                    if not isinstance(exc,ValueError):
                        available = False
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
                    detail_unavailable=not bool(desc),
                    posted_at=posted_at,
                )
            )

        return result
