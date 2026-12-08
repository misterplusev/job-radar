from __future__ import annotations

import html
import re
from typing import Any, List

from lib.http import session
from lib.text import norm
from providers.base import Job


SMARTRECRUITERS_API = "https://api.smartrecruiters.com/v1"
SMARTRECRUITERS_COMPANY = "Bet3651"
POSTINGS_URL = f"{SMARTRECRUITERS_API}/companies/{SMARTRECRUITERS_COMPANY}/postings"
PAGE_SIZE = 100
REQUEST_TIMEOUT = 60
ATS_NAME = "SmartRecruiters"
DESCRIPTION_SECTIONS = (
    "companyDescription",
    "jobDescription",
    "qualifications",
    "additionalInformation",
)


def detail_url(posting_id: str) -> str:
    return f"{POSTINGS_URL}/{posting_id}"


def _get_json(client, url: str, *, params: dict | None = None) -> dict:
    response = client.get(url, params=params, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise RuntimeError(f"SmartRecruiters returned a non-object response for {url}")
    return data


def fetch_all_postings(client, page_size: int = PAGE_SIZE) -> list[dict]:
    """Read every posting while rejecting partial or shifting page snapshots."""
    if page_size <= 0:
        raise ValueError("page_size must be positive")

    postings: list[dict] = []
    expected_total: int | None = None
    offset = 0

    while expected_total is None or offset < expected_total:
        data = _get_json(
            client,
            POSTINGS_URL,
            params={"limit": page_size, "offset": offset},
        )
        content = data.get("content")
        if not isinstance(content, list):
            raise RuntimeError("SmartRecruiters list response is missing content[]")

        try:
            page_offset = int(data["offset"])
            total_found = int(data["totalFound"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError("SmartRecruiters list response has invalid pagination metadata") from exc

        if page_offset != offset:
            raise RuntimeError(
                f"SmartRecruiters returned offset {page_offset}; expected {offset}"
            )
        if total_found < 0:
            raise RuntimeError("SmartRecruiters returned a negative totalFound")
        if expected_total is None:
            expected_total = total_found
        elif total_found != expected_total:
            raise RuntimeError(
                "SmartRecruiters totalFound changed during pagination; retry for a coherent snapshot"
            )

        if not content:
            if offset < expected_total:
                raise RuntimeError(
                    "SmartRecruiters returned an empty page before the advertised total "
                    f"({offset}/{expected_total})"
                )
            break

        postings.extend(content)
        offset += len(content)

    if expected_total is None:
        raise RuntimeError("SmartRecruiters pagination did not return a first page")
    if len(postings) != expected_total:
        raise RuntimeError(
            "SmartRecruiters pagination count mismatch "
            f"({len(postings)}/{expected_total})"
        )

    posting_ids = [str(item.get("id") or "").strip() for item in postings]
    if any(not posting_id for posting_id in posting_ids):
        raise RuntimeError("SmartRecruiters returned a posting without an id")
    if len(set(posting_ids)) != len(posting_ids):
        raise RuntimeError("SmartRecruiters returned duplicate posting ids across pages")
    return postings


def fetch_posting_detail(client, posting_id: str) -> dict:
    return _get_json(client, detail_url(posting_id))


def _section_html(detail: dict) -> str:
    sections = ((detail.get("jobAd") or {}).get("sections") or {})
    parts: list[str] = []
    for name in DESCRIPTION_SECTIONS:
        section = sections.get(name) or {}
        value = section.get("text") if isinstance(section, dict) else section
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())
    return "\n\n".join(parts)


def _strip_html(value: str) -> str:
    value = re.sub(r"(?i)<br\s*/?>|</(?:p|li|div|h[1-6])>", "\n", value or "")
    return norm(html.unescape(re.sub(r"<[^>]+>", "", value)))


def _location(item: dict) -> str | None:
    location = item.get("location") or {}
    if not isinstance(location, dict):
        return None
    full = str(location.get("fullLocation") or "").strip()
    if full:
        return full
    parts = [location.get("city"), location.get("region"), location.get("country")]
    rendered = ", ".join(str(part).strip() for part in parts if part)
    return rendered or None


def parse_posting(summary: dict, detail: dict, company: str) -> Job:
    posting_id = str(detail.get("id") or summary.get("id") or "").strip()
    title = str(detail.get("name") or summary.get("name") or "").strip()
    url = str(detail.get("applyUrl") or detail.get("postingUrl") or "").strip()
    if not posting_id or not title or not url:
        raise RuntimeError("SmartRecruiters detail is missing id, name, or application URL")

    description_raw = _section_html(detail)
    description_clean = _strip_html(description_raw)
    return Job(
        company=company,
        title=title,
        url=url,
        location=_location(detail) or _location(summary),
        description_raw=description_raw,
        description_clean=description_clean,
        description=description_clean,
        is_active=bool(detail.get("active", True)),
        ats=ATS_NAME,
        posted_at=detail.get("releasedDate") or summary.get("releasedDate") or None,
    )


class Bet365Provider:
    def __init__(self, client: Any | None = None, page_size: int = PAGE_SIZE):
        self.company = "bet365"
        self._client = client
        self._page_size = page_size

    def scrape(self) -> List[Job]:
        client = self._client or session()
        postings = fetch_all_postings(client, self._page_size)
        jobs: list[Job] = []
        for posting in postings:
            posting_id = str(posting["id"])
            detail = fetch_posting_detail(client, posting_id)
            jobs.append(parse_posting(posting, detail, self.company))
        return jobs
