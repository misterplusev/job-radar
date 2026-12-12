"""Read employer-published RSS and cross-check against the public jobs sitemap."""
from datetime import timezone
from email.utils import parsedate_to_datetime
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree
from bs4 import BeautifulSoup
from jobradar.models import Job, clean_ws
from .base import Provider, http_get


def _xml(body):
    if len(body) > 8000000 or b"<!DOCTYPE" in body.upper():
        raise ValueError("Untrusted or excessive XML")
    return ElementTree.fromstring(body)


def _id(url):
    address = urlsplit(url)
    if address.scheme == "https" and address.netloc == "careers.moove.io":
        found = re.fullmatch(r"/jobs/([0-9]+)(?:-[^/]+)?/?", address.path)
        if found:
            return found[1]
    return None


class TeamtailorProvider(Provider):
    source = "teamtailor"

    def fetch(self, run_id):
        if self.slug != "moove":
            raise ValueError("Unregistered Teamtailor board")
        rss = _xml(http_get("https://careers.moove.io/jobs.rss").content)
        sitemap = _xml(http_get("https://careers.moove.io/sitemap.xml").content)
        expected = {_id(loc.text or "") for loc in sitemap.findall(".//{*}loc")} - {None}
        jobs = {}
        for item in rss.findall(".//{*}item"):
            def field(key):
                return clean_ws(item.findtext("{*}" + key))
            url = field("link") or field("guid")
            ident = _id(url)
            title = field("title")
            if not ident or not title or ident in jobs:
                raise ValueError("Missing or duplicate Moove identity")
            desc = BeautifulSoup(field("description"), "html.parser").get_text(" ", strip=True)
            posted = field("pubDate")
            date = parsedate_to_datetime(posted).astimezone(timezone.utc).isoformat() if posted else None
            locations = []
            for loc in item.findall("{*}locations/{*}location"):
                def part(key):
                    return clean_ws(loc.findtext("{*}" + key))
                label = ", ".join(dict.fromkeys(filter(None, (part("city"), part("country")))))
                label = label or part("name") or clean_ws(loc.text)
                if label and label not in locations:
                    locations.append(label)
            location = " / ".join(locations) or field("location") or field("city") or title.partition(" | ")[2]
            if not location and field("remoteStatus") == "fully":
                location = "Remote"
            jobs[ident] = Job(company="Moove", title=title, url=url.split("?")[0].split("#")[0],
                              location=location or None, description=desc, posted_at=date,
                              source=self.source, provider_slug=self.slug, run_id=run_id)
        if not jobs or not expected or expected != jobs.keys():
            raise ValueError(f"Moove inventory mismatch, RSS {len(jobs)}, sitemap {len(expected)}, "
                             f"missing {len(expected-jobs.keys())}, extra {len(jobs.keys()-expected)}")
        return list(jobs.values())
