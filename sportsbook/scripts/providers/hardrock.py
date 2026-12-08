from __future__ import annotations

import os
import re
import time
from contextlib import closing
from typing import List

from bs4 import BeautifulSoup

from lib.complete_listings import full_listings, read_detail
from lib.http import session
from lib.workday_detail_cache import ordered_details
from lib.workday_http import WorkdayHTTP, WorkdayChallenge, WorkdayDeferred
from requests import RequestException
from providers._hardrock_index import employer_index
from lib.text import clean_ws, norm
from providers.base import Job
from providers._role_filter import filter_enabled, is_corporate_role

LIST_API = "https://seminolehardrock.wd503.myworkdayjobs.com/wday/cxs/seminolehardrock/seminolehardrockcareers/jobs"
DETAIL_API_BASE = "https://seminolehardrock.wd503.myworkdayjobs.com/wday/cxs/seminolehardrock/seminolehardrockcareers"
DETAIL_WEB_BASE = "https://seminolehardrock.wd503.myworkdayjobs.com/en-US/seminolehardrockcareers"
PAGE_SIZE = 20

# Toggle via env var HARD_ROCK_FILTER (default 1=enabled). Set to 0 to scrape ALL jobs.
_FILTER_ENABLED = os.environ.get("HARD_ROCK_FILTER", "1").strip().lower() in ("1", "true", "yes")

# Include patterns for corporate/office roles (only used when filter is enabled).
_INCLUDE_PATTERNS = re.compile(
    r"(?i)"
    r"(sportsbook|betting|gaming)"
    r"|(analyst|engineer|developer|architect|scientist)"
    r"|(manager|director|vp\b|vice\s*president|head\s+of|chief|officer|supervisor)"
    r"|(marketing|product|design|ux\b|creative)"
    # FIX 2026-08-10: "accounting" never matches "Accountant" / "Accounts Payable", so the
    # allowlist was dropping 9 real finance roles (Accountant I/II/III, Accounts Payable
    # Specialist, Accounts Receivable Specialist, Payroll Accountant, Financial Assistant,
    # Senior Accountant III). Verified against the 1,527 Hard Rock titles in production.
    r"|(financ|account|payroll|audit|tax|treasury|controller|bookkeep)"
    r"|(legal|compliance|risk|regulatory|audit|internal\s*control)"
    r"|(human\s*resources|hr\b|talent|recruit|people\s+ops)"
    r"|(digital|technology|it\b|software|data|platform|infrastructure)"
    r"|(strategy|operations|business\s*(development|intelligence|affairs)|corporate)"
    r"|(sales|partner|account\s*(manager|executive)|client)"
    r"|(communications|public\s*relations|pr\b|brand)"
    r"|(project\s*manager|program\s*manager|scrum\s*master|product\s*owner)"
    r"|(administrative|executive\s*assistant|coordinator)"
    r"|(intern|trainee|apprentice)"
    r"|(quality\s*assurance|qa\b|test)"
    r"|(supply\s*chain|procurement|purchasing)"
    r"|(real\s*estate|facilities|construction)"
    r"|(sports|sponsorship|athlete)"
    r"|(research|insights|consumer)"
)

# Exclude patterns — roles clearly not sportsbook/corporate.
_EXCLUDE_WORDS = [
    "attendant", "bell person", "bellman", "bellhop",
    "cook", "chef", "kitchen", "culinary", "steward", "butcher",
    "barista", "bartender", "bar attendant", "bar porter", "barback", "server", "wait", "host",
    "busser", "expo",
    "cashier", "count team",
    "houseperson", "housekeeping", "housekeeper",
    "dealer", "table games",
    "slot", "evs ", "evs attendant", "floor attendant",
    "security", "surveillance", "guard",
    "front desk", "concierge", "valet",
    "spa ", "salon", "massage",
    "nightclub", "dayclub",
    "retail",
    "banquet", "catering",
    "warehouse", "inventory",
    "laundry", "grounds",
    "pool ", "recreation",
    # FIX 2026-08-10: food-service terms were absent, so titles containing "manager" /
    # "supervisor" / "coordinator" satisfied the allowlist and survived — 28 of them,
    # e.g. "Assistant General Manager, Cafe", "Beverage Manager", "Food & Beverage
    # Supervisor", "Assistant Manager, Restaurant", "Intern - F&B Administration".
    # Verified against the 1,527 Hard Rock titles in production.
    "cafe", "restaurant", "f&b", "food ", "beverage", "poker", "casino service",
]


def html_to_text(value: str) -> str:
    if not value:
        return ""
    soup = BeautifulSoup(value, "html.parser")
    return norm(soup.get_text("\n", strip=True))


def _is_relevant(title: str) -> bool:
    # CONSOLIDATED 2026-08-10: the term lists moved to providers/_role_filter.py so
    # Hard Rock and Wynn (and any future casino-hotel) cannot drift apart. The shared
    # module was extracted from this file verbatim; equivalence was verified by replaying
    # both against all live Hard Rock titles (156/157 identical; the one difference,
    # "General Manager, In Room Dining", is correctly reclassified as hospitality).
    return is_corporate_role(title, _FILTER_ENABLED)


class HardRockBetProvider:
    detail_web_base = DETAIL_WEB_BASE
    company = "Hard Rock Bet"

    def scrape(self) -> List[Job]:
        with closing(session()) as client:
            http = WorkdayHTTP(client.request, source=self.company)
            # Reserve time for the separate public careers index if Workday collection fails.
            http.deadline -= 20
            try:
                listings = full_listings(http, LIST_API, PAGE_SIZE)
            except (WorkdayChallenge, WorkdayDeferred, RequestException) as exc:
                print(f"[Hard Rock Bet] using employer careers index after {type(exc).__name__}")
                return employer_index(client, _is_relevant)
            jobs = []
            enrich = True
            use_public = os.environ.get("WORKDAY_LISTINGS_ENABLED") == "1" or bool(os.environ.get("WORKDAY_LISTINGS_FILE"))
            detail_deadline = time.monotonic() + 105
            if use_public:
                from lib.workday_public_detail import read_page, DetailUnavailable
                from urllib.parse import urlsplit
                host = urlsplit(DETAIL_WEB_BASE).hostname
            plan = ordered_details(listings, DETAIL_WEB_BASE, getattr(self, "saved_details", {}))
            for posting, fingerprint, cached, due in plan:
                title = clean_ws(posting.get("title") or "")
                if title and not _is_relevant(title):
                    continue
                path = posting["externalPath"]
                detail = None
                if enrich and due and use_public:
                    remaining = detail_deadline - time.monotonic()
                    if remaining < 3:
                        enrich = False
                    else:
                        try:
                            detail = read_page(client, DETAIL_WEB_BASE + path, host, remaining / 2)
                            time.sleep(0.4)
                        except (DetailUnavailable, RequestException) as exc:
                            print(f"[WORKDAY_DETAIL] Ending public detail reads: {type(exc).__name__}")
                            enrich = False
                elif enrich and due:
                    detail = read_detail(http, DETAIL_API_BASE + path)
                    if detail is None:
                        enrich = False
                fields = detail or {}
                title = title or clean_ws(fields.get("title") or "")
                if not title:
                    raise ValueError("Workday listing cannot be identified or filtered without a title")
                if not _is_relevant(title):
                    continue
                location = clean_ws(fields.get("location") or posting.get("locationsText") or "") or None
                description = html_to_text(fields.get("jobDescription") or "")
                start = fields.get("startDate")
                jobs.append(Job(company=self.company, title=title, url=DETAIL_WEB_BASE + path,
                                location=location, description_raw=description, description_clean=description,
                                description=description, posted_at=(start if "T" in start else f"{start}T00:00:00Z") if start else None,
                                detail_unavailable=not bool(description),
                                detail_cached=cached and not bool(description),
                                detail_refresh_deferred=due and not bool(description),
                                workday_listing_signature=fingerprint))
            return jobs