from __future__ import annotations

from typing import List

from lib.http import session
from lib.text import clean_ws, norm
from providers.base import Job

ALGOLIA_APP_ID = "RVMOB42DFH"
ALGOLIA_API_KEY = "a1d5c659ab2debdf6ff4c156a24d8c72"
ALGOLIA_INDEX = "production__ballcare2601__sort-published-date"
ALGOLIA_URL = f"https://{ALGOLIA_APP_ID.lower()}-dsn.algolia.net/1/indexes/{ALGOLIA_INDEX}/query"

INCLUDE_TEAMS = {
    "Information Technology",
    "Operations",
    "Executive Administration",
    "People Team, HR, & Payroll",
    "Legal & Compliance",
    "Product",
    "Technology",
    "Marketing",
    "Finance & Accounting",
    "Facilities & Environmental Services",
    "Administration",
}

INCLUDE_BUSINESS_UNITS = {"Interactive", "Corporate"}


class BallysProvider:
    company = "Bally's Corporation"

    def scrape(self) -> List[Job]:
        client = session()
        jobs: List[Job] = []
        page = 0
        hits_per_page = 200

        while True:
            try:
                response = client.post(
                    ALGOLIA_URL,
                    headers={
                        "X-Algolia-Application-Id": ALGOLIA_APP_ID,
                        "X-Algolia-API-Key": ALGOLIA_API_KEY,
                        "Content-Type": "application/json",
                    },
                    json={
                        "params": f"hitsPerPage={hits_per_page}&page={page}&attributesToRetrieve=business_unit,title,display_location,jd_url,team,contract_type,remote_type,country,country_code,display_salary,objectID&attributesToSnippet=description:50",
                    },
                    timeout=60,
                )
                response.raise_for_status()
                data = response.json()
                hits = data.get("hits") or []
                nb_pages = data.get("nbPages", 1)

                if not hits:
                    break

                for hit in hits:
                    business_unit = hit.get("business_unit") or ""
                    team = hit.get("team") or ""
                    title = hit.get("title") or ""

                    # Only include Interactive, Corporate, or relevant teams from Casinos & Resorts
                    if business_unit not in INCLUDE_BUSINESS_UNITS and team not in INCLUDE_TEAMS:
                        continue

                    jd_url = hit.get("jd_url") or ""
                    if not jd_url:
                        continue

                    full_url = f"https://careers.ballys.com{jd_url}"
                    location = hit.get("display_location") or ""
                    contract_type = hit.get("contract_type") or ""
                    remote_type = hit.get("remote_type") or ""

                    parts = [location]
                    if remote_type and remote_type != "On-site":
                        parts.append(remote_type)
                    if contract_type and contract_type != "Full Time":
                        parts.append(contract_type)
                    full_location = " | ".join(parts) if parts else None

                    jobs.append(Job(
                        company=self.company,
                        title=title,
                        url=full_url,
                        location=full_location,
                        description_raw="",
                        description_clean="",
                        description="",
                        posted_at=None,
                        is_active=True,
                    ))

                page += 1
                if page >= nb_pages:
                    break

            except Exception as e:
                # 2026-11-19: this used to stop and return the pages read so far as a complete result.
                # The publisher closes every stored posting that a successful result does not list, so one
                # failed page closed every posting on the unread pages. A failed page is a failed source:
                # it is recorded as an error and nothing is closed.
                raise RuntimeError(f"Bally's Algolia query failed on page {page}: {type(e).__name__}: {e}") from e

        print(f"[Bally's Corporation] Scraped {len(jobs)} relevant jobs (filtered from all business units)")
        return jobs
