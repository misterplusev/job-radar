"""Kambi links its hiring site to this Teamtailor board, which publishes a full RSS feed."""
from contextlib import closing
from email.utils import parsedate_to_datetime
import re
from urllib.parse import parse_qs, urljoin, urlsplit
from xml.etree import ElementTree as ET

from bs4 import BeautifulSoup
from lib.http import session
from lib.text import norm
from providers.base import ConfirmedEmptyJobs, Job

BOARD = "https://kambi.teamtailor.com/jobs"
FEED = BOARD + ".rss"
HOST = "kambi.teamtailor.com"
JOB_PATH = re.compile(r"/jobs/([1-9][0-9]*)-[^/?#]+/?$")


def job_id(url):
    parsed = urlsplit(url)
    match = JOB_PATH.fullmatch(parsed.path)
    if parsed.scheme == "https" and parsed.netloc == HOST and match and not parsed.query and not parsed.fragment:
        return match.group(1)
    return None


def career_cards(client):
    page = BOARD
    visited = set()
    cards = {}
    while page:
        if page in visited or len(visited) >= 30:
            raise ValueError("Repeated or excessive Kambi pagination")
        visited.add(page)
        reply = client.get(page, timeout=(6, 15), allow_redirects=False)
        reply.raise_for_status()
        if reply.status_code != 200:
            raise ValueError("Unexpected Kambi career board response")
        html = BeautifulSoup(reply.content, "html.parser")
        if len(visited) == 1:
            feeds = {urljoin(page, tag["href"]) for tag in html.select('link[type="application/rss+xml"][href]')}
            if FEED not in feeds:
                raise ValueError("Kambi's career board no longer advertises its expected public feed")
        for anchor in html.select("a[href]"):
            url = urljoin(page, anchor["href"])
            key = job_id(url)
            if key:
                if key in cards and cards[key] != url:
                    raise ValueError("Conflicting Kambi posting URLs")
                cards[key] = url
        next_links = {urljoin(page, a["href"]) for a in html.select('a[rel~=next][href], .pagination a.next[href]')}
        if len(next_links) > 1:
            raise ValueError("Ambiguous Kambi pagination")
        page = next(iter(next_links), None)
        if page:
            parts = urlsplit(page)
            query = parse_qs(parts.query)
            if parts.scheme != "https" or parts.netloc != HOST or parts.path.rstrip("/") != "/jobs" or set(query) != {"page"} or not query["page"][0].isdigit():
                raise ValueError("Unrecognized Kambi next-page URL")
    return cards


def rss_location(item):
    root = item.find("{*}locations")
    if root is None:
        return ""
    places = []
    for place in root:
        values = {}
        for field in place.iter():
            key = field.tag.rsplit("}", 1)[-1].lower()
            if field.text and field.text.strip():
                values[key] = field.text.strip()
        city = values.get("city") or values.get("name") or values.get("location")
        country = values.get("country") or values.get("countrycode")
        label = ", ".join(dict.fromkeys(x for x in (city, country) if x))
        if label and label not in places:
            places.append(label)
    return "; ".join(places)


class KambiProvider:
    company = "Kambi"

    def scrape(self):
        with closing(session()) as client:
            cards = career_cards(client)
            reply = client.get(FEED, timeout=(6, 20), allow_redirects=False)
            reply.raise_for_status()
            if reply.status_code != 200:
                raise ValueError("Unexpected Kambi RSS response")
            channel = ET.fromstring(reply.content).find("channel")
            if channel is None or "kambi" not in (channel.findtext("title") or "").lower():
                raise ValueError("Missing Kambi RSS channel")
            jobs = {}
            for item in channel.findall("item"):
                url = (item.findtext("link") or "").strip()
                key = job_id(url)
                title = (item.findtext("title") or "").strip()
                description = norm(BeautifulSoup(item.findtext("description") or "", "html.parser").get_text("\n", strip=True))
                date = parsedate_to_datetime(item.findtext("pubDate") or "").isoformat()
                if not key or key in jobs or not title or len(description) < 80:
                    raise ValueError("Invalid, duplicate or incomplete Kambi RSS vacancy")
                jobs[key] = Job(company=self.company, title=title, url=url, location=rss_location(item) or None,
                                description_raw=description, description_clean=description, description=description, posted_at=date)
            if cards != {key: job.url for key, job in jobs.items()}:
                raise ValueError(f"Kambi career board and RSS feed disagree ({len(cards)} / {len(jobs)})")
            return list(jobs.values()) if jobs else ConfirmedEmptyJobs()
