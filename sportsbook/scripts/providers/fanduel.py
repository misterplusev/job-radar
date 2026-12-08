"""Join FanDuel's published job cards to its Greenhouse board by requisition ID."""
from __future__ import annotations

import html
import re
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

from lib.http import session
from lib.text import norm, split_role_boiler
from providers.base import ConfirmedEmptyJobs, Job

LIST_URL = "https://www.fanduel.careers/open-positions/"
FEED_URL = "https://boards-api.greenhouse.io/v1/boards/fanduel/jobs?content=true"


def _career_cards(page):
    soup = BeautifulSoup(page, "html.parser")
    cards = {}
    for listing in soup.select(".irongforce-job-listing"):
        anchor = listing.select_one("h2 a[href]")
        if anchor is None:
            raise ValueError("FanDuel published a card without a job link")
        url = urljoin(LIST_URL, anchor["href"])
        parts = urlsplit(url)
        ids = parse_qs(parts.query).get("gh_jid", [])
        title = norm(anchor.get_text(" ", strip=True))
        if (parts.scheme != "https" or parts.hostname != "www.fanduel.careers"
                or not title or len(ids) != 1 or not ids[0].isdecimal()
                or anchor.get("data-gjlp-id") != ids[0] or ids[0] in cards):
            raise ValueError("FanDuel published a malformed or duplicate career card")
        cards[ids[0]] = (title, url)
    if not cards and not re.search(r"\bno (?:open positions|jobs (?:found|available))\b",
                                    soup.get_text(" ", strip=True), re.I):
        raise ValueError("FanDuel career board has no recognizable listings or empty-board message")
    return cards


class FanDuelProvider:
    company = "FanDuel"

    def scrape(self):
        with session() as client:
            page = client.get(LIST_URL, timeout=(8, 35))
            page.raise_for_status()
            cards = _career_cards(page.text)
            feed = client.get(FEED_URL, timeout=(8, 40))
            feed.raise_for_status()
            data = feed.json()
        rows = data.get("jobs") if isinstance(data, dict) else None
        meta = data.get("meta") if isinstance(data, dict) else None
        if (not isinstance(rows, list) or not isinstance(meta, dict)
                or type(meta.get("total")) is not int or meta["total"] != len(rows)):
            raise ValueError("FanDuel Greenhouse listing count is incomplete")
        by_id = {str(row["id"]): row for row in rows}
        if len(by_id) != len(rows) or cards.keys() != by_id.keys():
            raise ValueError(f"FanDuel career and ATS job IDs differ: {len(cards)} cards, {len(rows)} ATS rows")
        jobs = []
        for job_id, (title, url) in cards.items():
            row = by_id[job_id]
            body = html.unescape(row.get("content") or "")
            raw = norm(BeautifulSoup(body, "html.parser").get_text("\n", strip=True))
            if not raw:
                raise ValueError(f"FanDuel posting {job_id} has no published description")
            role, boiler = split_role_boiler(raw, role_anchor="THE POSITION",
                        tail_anchors=["privacy policy", "cookies", "equal opportunity"])
            role = role or raw
            jobs.append(Job(company=self.company, title=title, url=url,
                location=norm((row.get("location") or {}).get("name") or "") or None,
                description_raw=raw, description_clean=role,
                description=(role + "\n\n---\n\n" + boiler).strip() if boiler else role,
                posted_at=row.get("first_published") or None, is_active=True))
        # The career page and the listing agreed on every posting above; with none, the board is empty.
        return jobs if jobs else ConfirmedEmptyJobs()
