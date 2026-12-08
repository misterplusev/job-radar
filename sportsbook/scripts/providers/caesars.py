from __future__ import annotations

import json
import time
from typing import List
from urllib.parse import quote

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from lib.text import clean_ws, norm
from providers.base import Job

LIST_URL = "https://edmn.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_6001/requisitions"
API_BASE = "https://edmn.fa.us2.oraclecloud.com/hcmRestApi/resources/latest"
PAGE_SIZE = 25
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
BROWSER_ARGS = (
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-dev-shm-usage",
)


def launch_browser(chromium):
    """Launch Playwright's bundled Chromium in local and container runtimes."""
    return chromium.launch(headless=True, args=list(BROWSER_ARGS))


def html_to_text(value: str) -> str:
    if not value:
        return ""
    soup = BeautifulSoup(value, "html.parser")
    return norm(soup.get_text("\n", strip=True))


def build_list_url(offset: int) -> str:
    params = (
        f"onlyData=true"
        f"&expand=requisitionList.workLocation,requisitionList.otherWorkLocations,requisitionList.secondaryLocations"
        f"&finder=findReqs;siteNumber=CX_6001,facetsList=LOCATIONS%3BWORK_LOCATIONS%3BWORKPLACE_TYPES%3BTITLES%3BCATEGORIES%3BORGANIZATIONS%3BPOSTING_DATES%3BFLEX_FIELDS,limit={PAGE_SIZE},offset={offset},sortBy=POSTING_DATES_DESC"
    )
    return f"{API_BASE}/recruitingCEJobRequisitions?{params}"


def build_detail_url(job_id: str) -> str:
    encoded = quote(f'ById;Id="{job_id}"', safe="")
    return f"{API_BASE}/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder={encoded}"


class CaesarsProvider:
    company = "Caesars"

    def scrape(self) -> List[Job]:
        all_jobs: List[Job] = []
        total_jobs = 0

        with sync_playwright() as playwright:
            browser = launch_browser(playwright.chromium)
            context = browser.new_context(
                user_agent=UA,
                viewport={"width": 1440, "height": 2200},
                locale="en-US",
            )
            page = context.new_page()

            page.goto(LIST_URL, wait_until="networkidle", timeout=120000)
            time.sleep(4)

            # Phase 1: list all jobs via paginated API calls
            requisitions = []
            offset = 0
            while True:
                url = build_list_url(offset)
                result = page.evaluate(f"""async (url) => {{
                    const resp = await fetch(url, {{headers: {{'Accept': 'application/json'}}}});
                    const data = await resp.json();
                    const item = data.items[0];
                    return {{
                        totalJobs: item.TotalJobsCount,
                        limit: item.Limit,
                        offset: item.Offset,
                        reqs: item.requisitionList.map(r => ({{
                            id: r.Id,
                            title: r.Title,
                            location: r.PrimaryLocation || '',
                            postedDate: r.PostedDate || ''
                        }}))
                    }};
                }}""", url)

                if not result:
                    raise RuntimeError("Caesars list endpoint returned no result")

                reqs = result.get("reqs") or []
                if not reqs:
                    if total_jobs and len(requisitions) < total_jobs:
                        raise RuntimeError(
                            "Caesars pagination returned an empty page before "
                            f"the advertised total ({len(requisitions)}/{total_jobs})"
                        )
                    break

                total_jobs = int(result["totalJobs"])
                requisitions.extend(reqs)
                print(f"[Caesars][LIST] offset={offset} got={len(reqs)} total_seen={len(requisitions)} total={total_jobs}")

                page_limit = int(result.get("limit") or len(reqs))
                if page_limit <= 0:
                    raise RuntimeError("Caesars list endpoint returned a non-positive page limit")
                offset = int(result.get("offset") or offset) + page_limit
                if len(requisitions) >= total_jobs:
                    break
                if len(reqs) < page_limit:
                    raise RuntimeError(
                        "Caesars pagination returned a short page before "
                        f"the advertised total ({len(requisitions)}/{total_jobs})"
                    )

            # Phase 2: fetch details for each job via inline API calls
            for idx, req in enumerate(requisitions, start=1):
                try:
                    url = build_detail_url(req["id"])
                    detail = page.evaluate(f"""async (url) => {{
                        const resp = await fetch(url, {{headers: {{'Accept': 'application/json'}}}});
                        const data = await resp.json();
                        const item = data.items[0];
                        return {{
                            description: item.ExternalDescriptionStr || '',
                            responsibilities: item.ExternalResponsibilitiesStr || '',
                            qualifications: item.ExternalQualificationsStr || '',
                            workplaceType: item.WorkplaceType || '',
                            location: item.PrimaryLocation || '',
                        }};
                    }}""", url)

                    desc_parts = []
                    if detail.get("description"):
                        desc_parts.append(html_to_text(detail["description"]))
                    if detail.get("responsibilities"):
                        desc_parts.append("RESPONSIBILITIES\n" + html_to_text(detail["responsibilities"]))
                    if detail.get("qualifications"):
                        desc_parts.append("QUALIFICATIONS\n" + html_to_text(detail["qualifications"]))
                    description = "\n\n".join(p for p in desc_parts if p)

                    location = clean_ws(detail.get("location") or req.get("location") or "")
                    posted_at = req.get("postedDate") or None

                    all_jobs.append(
                        Job(
                            company=self.company,
                            title=clean_ws(req["title"]),
                            posted_at=posted_at,
                            url=f"https://edmn.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_6001/job/{req['id']}",
                            location=location,
                            description_raw=description,
                            description_clean=description,
                            description=description,
                            is_active=True,
                        )
                    )

                    if idx % 10 == 0:
                        print(f"[Caesars][DETAIL] {idx}/{len(requisitions)} desc_len={len(description)}")

                except Exception as err:
                    print(f"[Caesars][DETAIL] FAILED {idx}/{len(requisitions)} id={req['id']} err={type(err).__name__}: {err}")
                    # 2026-11-19: a posting whose detail request failed used to be left out of the result, and
                    # the publisher closes every stored posting a successful result does not list. Keep the
                    # posting from the listing; detail_unavailable keeps the description already stored.
                    all_jobs.append(
                        Job(
                            company=self.company,
                            title=clean_ws(req.get("title") or ""),
                            posted_at=req.get("postedDate") or None,
                            url=f"https://edmn.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_6001/job/{req['id']}",
                            location=clean_ws(req.get("location") or "") or None,
                            description_raw="",
                            description_clean="",
                            description="",
                            is_active=True,
                            detail_unavailable=True,
                        )
                    )

            try:
                page.close()
                context.close()
                browser.close()
            except Exception:
                pass

        return all_jobs
