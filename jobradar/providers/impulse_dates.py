"""Optional public Impulse Space detail enrichment. No inventory or delivery authority."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time

from bs4 import BeautifulSoup
import requests

from ..iso_time import read_timestamp

ORIGIN = 'https://impulsespace.pinpointhq.com'
POST = re.compile(re.escape(ORIGIN) + r'/(?:en/)?postings/[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}/?', re.I)
CACHE = Path('data/runtime/impulse-dates.json')


def timestamp(value):
    try:
        date = read_timestamp(value)
        if 2000 <= date.year and date <= datetime.now(timezone.utc):
            return date.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def posted(html, url):
    if not POST.fullmatch(url):
        return None
    values = set()
    for tag in BeautifulSoup(html, 'html.parser').select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.get_text())
        except (ValueError, RecursionError):
            continue
        entries = data if isinstance(data, list) else [data]
        for obj in entries:
            if not isinstance(obj, dict):
                continue
            graph = obj.get('@graph', [])
            for item in [obj] + (graph if isinstance(graph, list) else []):
                if not isinstance(item, dict) or item.get('@type') != 'JobPosting':
                    continue
                claimed = item.get('url')
                if claimed and (not isinstance(claimed, str) or not POST.fullmatch(claimed)
                                or claimed.rstrip('/').split('/')[-1] != url.rstrip('/').split('/')[-1]):
                    return None
                values.add(timestamp(item.get('datePosted')))
    return values.pop() if len(values) == 1 else None


def enrich(urls, limit=20, seconds=55):
    result = {}
    start = time.monotonic()
    with requests.Session() as http:
        for url in list(dict.fromkeys(urls))[:limit]:
            if not POST.fullmatch(url) or time.monotonic() - start >= seconds:
                break
            time.sleep(1.25)
            try:
                response = http.get(url, allow_redirects=False, timeout=(4, 8))
                if response.status_code != 200 or len(response.content) > 2500000:
                    break
                value = posted(response.content, url)
                if not value:
                    break
                result[url] = value
            except (requests.RequestException, ValueError, RecursionError):
                break
    return result


def known():
    try:
        data = json.loads(CACHE.read_text(encoding='utf-8'))
        if isinstance(data, dict):
            return {k: timestamp(v) for k,v in data.items() if POST.fullmatch(k) and timestamp(v)}
    except (OSError, ValueError):
        pass
    return {}
