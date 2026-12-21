from __future__ import annotations

from typing import List

from lib.http import session
from providers.base import Job

# REWRITTEN 2026-08-10 — same defect and same fix as novig.py.
# The previous implementation used the internal Ashby GraphQL endpoint
# (jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobBoardWithTeams), which returns no body
# text, so sleeper.py hardcoded description_raw/description_clean/description = "" and the
# board showed "(no description)" for every Novig row even though the listing page is full
# of text — e.g. jobs.ashbyhq.com/sleeper/22644de1-88c0-4e85-8e8b-83def9d5d840.
#
# Ashby's PUBLIC posting API returns everything we need in one unauthenticated call:
#   descriptionPlain (3,823 chars on the example above), descriptionHtml,
#   publishedAt (the employer's real posted date), jobUrl, location, department, isRemote
# Using it fixes the empty descriptions AND populates posted_at, which the freshness gate
# and the "discovered vs posted" display both depend on.
POSTING_API = "https://api.ashbyhq.com/posting-api/job-board/sleeper?includeCompensation=true"


class SleeperProvider:
    company = "Sleeper"

    def scrape(self) -> List[Job]:
        client = session()
        response = client.get(POSTING_API, timeout=60)
        response.raise_for_status()
        payload = response.json()
        postings = payload.get("jobs") or []
        print(f"[Sleeper] Found {len(postings)} postings")

        jobs: List[Job] = []
        for posting in postings:
            if posting.get("isListed") is False:
                continue
            title = (posting.get("title") or "").strip()
            if not title:
                raise ValueError("Sleeper posting missing title")

            url = (posting.get("jobUrl") or "").strip()
            if not url:
                job_id = posting.get("id")
                if not job_id:
                    raise ValueError("Sleeper posting missing url and id")
                url = f"https://jobs.ashbyhq.com/sleeper/{job_id}"

            location = (posting.get("location") or "").strip()
            department = (posting.get("department") or posting.get("team") or "").strip()
            if department and department.lower() not in location.lower():
                location = f"{location}, {department}" if location else department
            if posting.get("isRemote") and "remote" not in location.lower():
                location = f"{location} (Remote)" if location else "Remote"

            body = (posting.get("descriptionPlain") or "").strip()
            html = (posting.get("descriptionHtml") or "").strip()

            # publishedAt is the employer's own posted date — keep it verbatim so the
            # freshness gate compares against a real date, not our discovery time.
            posted_at = posting.get("publishedAt") or None

            jobs.append(
                Job(
                    company=self.company,
                    title=title,
                    url=url,
                    location=location or None,
                    description_raw=html or body,
                    description_clean=body,
                    description=body,
                    is_active=True,
                    posted_at=posted_at,
                )
            )

        print(f"[Sleeper] Scraped {len(jobs)} jobs")
        return jobs
