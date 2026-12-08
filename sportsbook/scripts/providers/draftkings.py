from __future__ import annotations

import re
import time
from typing import List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from playwright.sync_api import TimeoutError as PWTimeout, sync_playwright

from lib.text import clean_ws
from providers.base import Job

BASE = "https://careers.draftkings.com"
PAGE_SIZE = 20
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36"
BROWSER_ARGS = (
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-dev-shm-usage",
)


def launch_browser(chromium):
    """Launch Playwright's bundled Chromium in local and container runtimes."""
    return chromium.launch(headless=True, args=list(BROWSER_ARGS))


def extract_visible_total(text: str) -> Optional[int]:
    match = re.search(r"\bof\s+(\d{1,5})\b", text, flags=re.IGNORECASE)
    if not match:
        return None
    total = int(match.group(1))
    return total if 0 < total < 20000 else None


def list_page_url(page_num: int) -> str:
    return f"{BASE}/jobs/?page={page_num}&search=&pagesize={PAGE_SIZE}#results"


def parse_jobs_from_html(html: str):
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for anchor in soup.select('h2.card-title a[href^="/jobs/jr"]'):
        title = clean_ws(anchor.get_text(" ", strip=True))
        href = (anchor.get("href") or "").strip()
        if not title or not href:
            continue
        jobs.append({"title": title, "url": urljoin(BASE, href)})

    unique = {}
    for job in jobs:
        unique[job["url"]] = job
    return list(unique.values())


def sanitize_description(text: str) -> str:
    text = re.sub(r"(About DraftKings\s+){2,}", "About DraftKings ", text or "", flags=re.IGNORECASE)
    parts = re.split(r"(?<=[.!?])\s+", text)
    deduped = []
    previous = ""
    for part in parts:
        part = part.strip()
        if not part or part == previous:
            continue
        deduped.append(part)
        previous = part
    joined = " ".join(deduped)
    return joined


def extract_description(page) -> str:
    selectors = [
        ".job-description",
        ".posting-body",
        ".rich-text",
        ".description",
        ".job-details",
        ".job-posting-content",
        "main article",
        "main",
    ]
    for selector in selectors:
        try:
            element = page.query_selector(selector)
            if not element:
                continue
            text = clean_ws(element.text_content() or "")
            if text and len(text) > 200:
                return sanitize_description(text)
        except Exception:
            pass

    body = page.query_selector("body")
    return sanitize_description(clean_ws(body.text_content() or "")) if body else ""


def extract_location(page) -> Optional[str]:
    selectors = [
        '[data-qa="job-location"]',
        ".job-location",
        ".location",
        ".job-meta",
        "main",
        "body",
    ]
    text = ""
    for selector in selectors:
        try:
            element = page.query_selector(selector)
            if element:
                text = clean_ws(element.text_content() or "")
                if text:
                    break
        except Exception:
            pass

    patterns = [
        r"Location\s*[:\-]\s*([A-Za-z0-9 ,\-/()]+)",
        r"(Remote\s*-\s*[A-Za-z0-9 ,\-/()]+)",
        r"\b([A-Z][a-zA-Z]+,\s*[A-Z]{2}\b)",
        r"\b([A-Z][a-zA-Z]+,\s*[A-Z]{2}\s+[A-Z][a-zA-Z]+,\s*[A-Z]{2}\b)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return clean_ws(match.group(1))
    return None


def goto_with_retry(page, url: str, timeout_ms: int = 90000, attempts: int = 4):
    last_err = None
    for attempt in range(1, attempts + 1):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            return
        except PWTimeout as err:
            last_err = err
            try:
                page.goto(url, wait_until="load", timeout=timeout_ms)
                return
            except Exception as inner_err:
                last_err = inner_err
        except Exception as err:
            last_err = err

        message = str(last_err)
        transient = any(
            marker in message
            for marker in [
                "ERR_NETWORK_CHANGED",
                "ERR_INTERNET_DISCONNECTED",
                "ERR_CONNECTION_RESET",
                "ERR_CONNECTION_CLOSED",
                "ERR_CONNECTION_ABORTED",
                "ERR_TIMED_OUT",
                "Timeout",
            ]
        )
        if attempt < attempts and transient:
            time.sleep(attempt * 2)
            continue
        raise last_err


class DraftKingsProvider:
    company = "DraftKings"

    def scrape(self) -> List[Job]:
        visible_total = None
        all_seen = {}

        with sync_playwright() as playwright:
            browser = launch_browser(playwright.chromium)
            context = browser.new_context(
                user_agent=UA,
                viewport={"width": 1440, "height": 2200},
                locale="en-US",
            )

            list_page = context.new_page()
            page_num = 1
            while True:
                url = list_page_url(page_num)
                goto_with_retry(list_page, url)
                time.sleep(1.5)

                html = list_page.content()
                text = clean_ws(list_page.text_content("body") or "")
                page_jobs = parse_jobs_from_html(html)

                if visible_total is None:
                    visible_total = extract_visible_total(text)

                new_added = 0
                for job in page_jobs:
                    if job["url"] not in all_seen:
                        all_seen[job["url"]] = job
                        new_added += 1

                print(
                    f"[DraftKings][LIST] page={page_num} jobs_on_page={len(page_jobs)} "
                    f"new_added={new_added} total_seen={len(all_seen)}"
                )

                if not page_jobs:
                    if page_num == 1:
                        # The first page always lists jobs when the site answers normally. Record what the page
                        # showed in place of them (2026-11-19: nothing listed at 09:38 and 10:20 UTC).
                        raise RuntimeError("DraftKings listing page 1 showed no jobs; the page says: "
                                           + repr(text[:200]))
                    if visible_total and len(all_seen) < visible_total:
                        raise RuntimeError(
                            "DraftKings returned an empty page before "
                            f"the advertised total ({len(all_seen)}/{visible_total})"
                        )
                    break
                if new_added == 0:
                    if visible_total and len(all_seen) < visible_total:
                        raise RuntimeError(
                            "DraftKings pagination stopped making progress before "
                            f"the advertised total ({len(all_seen)}/{visible_total})"
                        )
                    break
                if visible_total and len(all_seen) >= visible_total:
                    break
                page_num += 1

            detail_page = context.new_page()
            jobs: List[Job] = []
            items = list(all_seen.values())
            for idx, item in enumerate(items, start=1):
                try:
                    goto_with_retry(detail_page, item["url"])
                    time.sleep(0.75)
                    description = extract_description(detail_page)
                    location = extract_location(detail_page)
                    jobs.append(
                        Job(
                            company=self.company,
                            title=item["title"],
                            url=item["url"],
                            location=location,
                            description_raw=description,
                            description_clean=description,
                            description=description,
                            is_active=True,
                        )
                    )
                    if idx % 10 == 0 or idx == len(items):
                        print(f"[DraftKings][DETAIL] {idx}/{len(items)} desc_len={len(description)}")
                except Exception as err:
                    print(f"[DraftKings][DETAIL] FAILED {idx}/{len(items)} url={item['url']} err={type(err).__name__}: {err}")
                    # 2026-11-19: a posting whose detail page failed used to be left out of the result, and
                    # the publisher closes every stored posting a successful result does not list. Keep the
                    # posting from the listing; detail_unavailable keeps the description already stored.
                    jobs.append(
                        Job(
                            company=self.company,
                            title=item["title"],
                            url=item["url"],
                            location=None,
                            description_raw="",
                            description_clean="",
                            description="",
                            is_active=True,
                            detail_unavailable=True,
                        )
                    )

            try:
                detail_page.close()
                list_page.close()
                context.close()
                browser.close()
            except Exception:
                pass

        return jobs

