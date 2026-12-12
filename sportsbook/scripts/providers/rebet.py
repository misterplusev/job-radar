from __future__ import annotations

import os
import re
import time
from typing import List, Optional

from lib.http import session
from lib.text import clean_ws
from providers.base import Job, SourceBlocked, ConfirmedEmptyJobs
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlsplit

try:
    from curl_cffi import requests as curl_requests
except ImportError:
    curl_requests = None

# Rebet moved from Greenhouse (board deleted, 404 as of 2026-10-05) to Gusto.
# Board URL supplied by the operator: jobs.gusto.com/boards/rebet-inc-5bf1c2a5-...
BASE_URL = "https://jobs.gusto.com"
BOARD_URL = (
    "https://jobs.gusto.com/boards/rebet-inc-5bf1c2a5-f958-41da-a8b8-c586d812b2da"
)

# jobs.gusto.com sits behind Cloudflare's managed challenge. Since 2026-10-09 it
# 403s ALL datacenter egress this pipeline runs on (HF Space AWS, GH Actions
# Azure) regardless of HTTP headers: cf-mitigated: challenge / "Just a moment".
# Three-lane fetch (2026-10-25):
#   Lane 1 - direct curl_cffi GET impersonating Chrome's TLS fingerprint
#   (clean-IP egress passes; kept first so the provider is VM-independent if
#   Cloudflare ever relaxes).
#   Lane 2 - real Chromium via Playwright. The Space already ships Chromium for
#   DraftKings/Caesars; a real browser can pass the managed JS challenge that
#   blocks datacenter curl_cffi. This is the free path that removes the VM
#   dependency if Cloudflare accepts the browser.
#   Lane 3 - SSH forced-command relay on abet-scraper-amd (Oracle datacenter
#   egress passes with curl_cffi intermittently). The relay keypair can ONLY run
#   the allowlisted fetch script (authorized_keys restrict,command=). Private
#   key arrives via the GUSTO_RELAY_SSH_KEY space secret, "\n"-encoded one-liner.
BROWSER_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

BROWSER_PROFILE_DIR = os.path.join(
    os.environ.get("ABET_BASE_DIR", "/home/user/app"),
    "data",
    "rebet_browser_profile",
)

RELAY_HOST = "170.9.62.134"
RELAY_USER = "ubuntu"
RELAY_HOST_ED25519_KEY_B64 = (
    "AAAAC3NzaC1lZDI1NTE5AAAAIEltGat95gjakwAt6h411Z6FuVA8BUjeQXVettlNWXyo"
)

def parse_board(page: str) -> List[Job]:
    """Validate employer identity and every posting before allowing any closures."""
    if _page_is_challenge(page):
        raise SourceBlocked("Rebet returned a challenge")
    soup = BeautifulSoup(page, "html.parser")
    text = clean_ws(soup.get_text(" ", strip=True))
    if "rebet" not in text.lower() or soup.select_one('a[rel~=next], a[href*="?page="]'):
        raise ValueError("Wrong or paginated Rebet board")
    jobs = {}
    for a in soup.select('a[href*="/postings/"]'):
        link = urlsplit(urljoin(BASE_URL, a["href"]))
        if (link.scheme != "https" or link.netloc != "jobs.gusto.com" or
                not re.fullmatch(r"/postings/rebet-[a-z0-9_-]+/?", link.path, re.I)):
            raise ValueError("Unrecognized posting link on Rebet")
        url = BASE_URL + link.path.rstrip("/")
        heading = a.select_one('h3, h2, h4, [role=heading], [data-testid="job-title"]')
        if not heading:
            raise ValueError("Missing Rebet job heading")
        title = clean_ws(heading.get_text(" ", strip=True))
        loc = a.select_one('[data-testid="location"], p.text-gray-500.flex, [itemprop="jobLocation"]')
        location = clean_ws(loc.get_text(" ", strip=True)) if loc else None
        if not title or url in jobs:
            raise ValueError("Missing title or duplicate Rebet posting")
        jobs[url] = Job(company="Rebet", title=title, url=url, location=location,
                        description_raw="", description_clean="", description="", ats="gusto")
    if not jobs:
        if re.search(r"no (?:current |open |available )?(?:positions|openings|jobs) (?:available|at this time|right now)", text, re.I):
            return ConfirmedEmptyJobs()
        raise ValueError("Rebet board has no verified postings or explicit empty state")
    return list(jobs.values())


def description_from_posting(html, title):
    soup = BeautifulSoup(html, "html.parser")
    norm = lambda text: re.sub(r"[^a-z0-9]+", "", text.casefold())
    body = soup.get_text(" ", strip=True)
    if "rebet" not in body.casefold() or norm(title) not in norm(body):
        return ""
    for node in soup.select('h2, h3, h4, [role=heading]'):
        if node.get_text(" ", strip=True).casefold() not in ("description", "job description"):
            continue
        parts = []
        for element in node.find_all_next(string=True):
            if element.parent.name in ("script","style") or node in element.parents:
                continue
            text = clean_ws(str(element))
            if text.casefold() in ("apply", "apply now", "salary", "your privacy choices"):
                break
            if text:
                parts.append(text)
        text = " ".join(parts)
        if 80 <= len(text) <= 50000:
            return text
    return ""


def add_descriptions(jobs, fetch):
    # The accepted board remains authoritative even if a detail is unavailable.
    for job in jobs:
        job.detail_unavailable = True
    start = time.monotonic()
    for job in jobs[:10]:
        if time.monotonic() - start > 40:
            break
        try:
            status, final_url, html = fetch(job.url)
            if status in (403, 429) or _page_is_challenge(html):
                break
            if status != 200 or final_url.rstrip("/") != job.url:
                continue
            text = description_from_posting(html, job.title)
            if text:
                job.description = job.description_clean = text
                job.detail_unavailable = False
        except Exception as exc:
            print("[Rebet] detail unavailable",type(exc).__name__)
    print("[Rebet] verified descriptions", sum(bool(j.description) for j in jobs), "of",len(jobs))
    return jobs


def _page_is_challenge(page: str) -> bool:
    return "Just a moment" in page or "challenges.cloudflare.com" in page


def _fetch_direct() -> Optional[str]:
    """Lane 1: direct fetch of the board. Returns HTML, or None if blocked."""
    if curl_requests is not None:
        try:
            response = curl_requests.get(
                BOARD_URL, impersonate="chrome124", timeout=60
            )
            status, page = response.status_code, response.text
        except Exception as exc:
            print(f"[Rebet] direct curl_cffi fetch failed: {exc}")
            return None
    else:
        try:
            client = session()
            response = client.get(BOARD_URL, headers=BROWSER_HEADERS, timeout=60)
            status, page = response.status_code, response.text
        except Exception as exc:
            print(f"[Rebet] direct requests fetch failed: {exc}")
            return None
    if status == 404:
        raise RuntimeError("Rebet Gusto board is gone (404): " + BOARD_URL)
    if status == 200 and not _page_is_challenge(page):
        return page
    print(f"[Rebet] direct fetch blocked (status={status})")
    _REFUSALS.append(f"direct status {status}" + (" challenge page" if _page_is_challenge(page) else ""))
    return None


_RELAY_LAST_ERROR = ""
# What the site itself answered when it refused a request in this run (evidence for SourceBlocked).
_REFUSALS: list = []


def _fetch_via_browser() -> Optional[List[Job]]:
    """Lane 2: real Chromium via Playwright, with a persistent profile.

    The Space's Docker image already contains Chromium (DraftKings/Caesars use
    it). A real browser executes Cloudflare's managed challenge instead of
    presenting a bare TLS fingerprint. The profile is kept in data/ so the
    cf_clearance cookie survives between runs in the same container; without it
    every run looks like a brand-new visitor and gets challenged again.
    """
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        print(f"[Rebet] Playwright unavailable: {type(exc).__name__}: {exc}")
        return None

    try:
        os.makedirs(BROWSER_PROFILE_DIR, exist_ok=True)
        for lock in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
            try:
                os.remove(os.path.join(BROWSER_PROFILE_DIR, lock))
            except FileNotFoundError:
                pass
    except Exception:
        pass

    context = None
    try:
        with sync_playwright() as pw:
            context = pw.chromium.launch_persistent_context(
                BROWSER_PROFILE_DIR,
                headless=True,
                args=["--disable-blink-features=AutomationControlled"],
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1366, "height": 900},
                locale="en-US",
            )
            page = context.pages[0] if context.pages else context.new_page()
            for attempt in range(1, 3):
                page.goto(BOARD_URL, wait_until="domcontentloaded", timeout=30000)
                try:
                    page.wait_for_selector('a[href^="/postings/"]', timeout=15000)
                except Exception:
                    pass
                html = page.content()
                if not _page_is_challenge(html) and "/postings/" in html:
                    print(f"[Rebet] browser received HTML, awaiting validation on attempt {attempt}/2")
                    jobs = parse_board(html)
                    def fetch(link):
                        reply = page.goto(link, wait_until="domcontentloaded", timeout=10000)
                        return reply.status, page.url, page.content()
                    return add_descriptions(jobs, fetch)
                print(f"[Rebet] browser lane attempt {attempt}/2 blocked")
                if _page_is_challenge(html):
                    _REFUSALS.append("browser saw the challenge page")
                page.wait_for_timeout(5000)
            return None
    except Exception as exc:
        print(f"[Rebet] browser lane failed: {type(exc).__name__}: {exc}")
        return None
    finally:
        try:
            if context is not None:
                context.close()
        except Exception:
            pass


def _fetch_via_relay() -> Optional[str]:
    """Lane 2: fetch via the abet-scraper-amd SSH forced-command relay.

    Retries because the relay's upstream (Gusto/Cloudflare) intermittently
    returns 403 to the VM's egress. Three short attempts with backoff fit
    inside the 180s provider timeout.
    """
    global _RELAY_LAST_ERROR
    _RELAY_LAST_ERROR = ""
    key_text = os.environ.get("GUSTO_RELAY_SSH_KEY", "")
    if not key_text:
        _RELAY_LAST_ERROR = "GUSTO_RELAY_SSH_KEY not set"
        print("[Rebet] GUSTO_RELAY_SSH_KEY not set - relay lane unavailable")
        return None

    for attempt in range(1, 4):
        rc = -1
        page = ""
        err = ""
        try:
            import base64
            import io

            import paramiko

            key_clean = key_text.replace("\\n", "\n")
            if not key_clean.endswith("\n"):
                key_clean += "\n"
            pkey = paramiko.Ed25519Key.from_private_key(io.StringIO(key_clean))
            host_key = paramiko.Ed25519Key(
                data=base64.b64decode(RELAY_HOST_ED25519_KEY_B64)
            )

            client = paramiko.SSHClient()
            client.get_host_keys().add(RELAY_HOST, "ssh-ed25519", host_key)
            client.set_missing_host_key_policy(paramiko.RejectPolicy())
            client.connect(
                RELAY_HOST,
                username=RELAY_USER,
                pkey=pkey,
                timeout=15,
                banner_timeout=15,
                auth_timeout=15,
            )
            try:
                _, stdout, stderr = client.exec_command("gusto_board", timeout=30)
                page = stdout.read().decode("utf-8", "replace")
                rc = stdout.channel.recv_exit_status()
                err = stderr.read().decode("utf-8", "replace").strip()
            finally:
                client.close()
        except Exception as exc:
            _RELAY_LAST_ERROR = f"{type(exc).__name__}: {exc}"
            print(f"[Rebet] SSH relay attempt {attempt}/3 failed: {_RELAY_LAST_ERROR}")
            time.sleep(2 * attempt)
            continue

        if rc == 0 and page and not _page_is_challenge(page):
            print(f"[Rebet] SSH relay received HTML, awaiting validation on attempt {attempt}/3")
            return page

        _RELAY_LAST_ERROR = f"rc={rc} len={len(page)} err={err[:160]}"
        if "403" in err or _page_is_challenge(page):
            _REFUSALS.append("relay " + (err[:60] or "challenge page"))
        print(f"[Rebet] SSH relay attempt {attempt}/3 rejected: {_RELAY_LAST_ERROR}")
        time.sleep(2 * attempt)

    print(f"[Rebet] SSH relay failed after 3 attempts: {_RELAY_LAST_ERROR}")
    return None


class RebetProvider:
    company = "Rebet"

    def scrape(self) -> List[Job]:
        del _REFUSALS[:]
        page = _fetch_direct()
        if page is None:
            print("[Rebet] trying Playwright browser lane")
            page = _fetch_via_browser()
        if page is None:
            print("[Rebet] trying VM SSH relay lane")
            page = _fetch_via_relay()
        if page is None and _REFUSALS:
            # The site answered and refused (HTTP 403 or its challenge page). That is "blocked", not a failed
            # scrape: the stored jobs stay open with the time they were last verified.
            raise SourceBlocked("jobs.gusto.com refused the request (" + "; ".join(dict.fromkeys(_REFUSALS)) + "): " + BOARD_URL)
        if page is None:
            raise RuntimeError(
                "Gusto board unreachable: direct fetch blocked, browser lane "
                "failed, and SSH relay failed after 3 attempts "
                f"({_RELAY_LAST_ERROR}) - see [Rebet] log lines above: " + BOARD_URL
            )

        if isinstance(page, list):
            return page
        def fetch(link):
            reply = session().get(link, timeout=10, allow_redirects=False)
            return reply.status_code, reply.url, reply.text
        return add_descriptions(parse_board(page), fetch)
