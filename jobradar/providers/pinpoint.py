"""Impulse Space publishes its jobs on its own site and delegates details to Pinpoint."""
import re
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
from ..models import Job, clean_ws
from .base import Provider, http_get
from .impulse_dates import CACHE, enrich, known, timestamp


class PinpointProvider(Provider):
    source = 'pinpoint'

    def fetch(self, run_id):
        if self.slug != 'impulsespace':
            raise ValueError('Unrecognized Pinpoint employer')
        # The employer's list is authoritative. A detail feed never adds/omits jobs.
        site = http_get('https://www.impulsespace.com/careers', retries=0)
        soup = BeautifulSoup(site.content, 'html.parser')
        count = re.search(r'\b(\d+)\s+open positions?\b', soup.get_text(' ', strip=True), re.I)
        if not count or not 0 < int(count[1]) <= 3000:
            raise ValueError('Impulse Space employer total missing or out of bounds')
        listings = {}
        for tag in soup.select('a[href]'):
            url = tag['href']
            parts = urlsplit(url)
            if parts.netloc != 'impulsespace.pinpointhq.com' or '/postings/' not in parts.path:
                continue
            if parts.scheme != 'https' or not re.fullmatch(r'/(?:en/)?postings/[a-f0-9-]{36}/?', parts.path, re.I):
                raise ValueError('Unknown employer posting identity')
            pieces = list(tag.stripped_strings)
            key = parts.path.rstrip('/').split('/')[-1]
            if not pieces or key in listings:
                raise ValueError('Malformed or duplicate employer posting')
            listings[key] = (url, clean_ws(pieces[0]), clean_ws(' '.join(pieces[1:])))
        if len(listings) != int(count[1]):
            raise ValueError(f'Impulse Space expected {count[1]} links, parsed {len(listings)}')
        details = {}
        try:
            data = http_get('https://impulsespace.pinpointhq.com/postings.json', retries=0).json()
            for item in data.get('data', []):
                link = urlsplit(item.get('url') or '')
                if link.hostname == 'impulsespace.pinpointhq.com':
                    details[link.path.rstrip('/').split('/')[-1]] = item
        except (ValueError, AttributeError, TypeError, OSError):
            # Keep the complete corporate list even if only detail hydration failed.
            details = {}
        dates = known()
        for key, (url, _, _) in listings.items():
            item = details.get(key, {})
            date = timestamp(item.get('published_at')) or timestamp(item.get('publishedAt'))
            if date:
                dates.setdefault(url, date)
        # The public cache is created only by the hosted robotics workflow.
        # A failed detail feed may signal a refusal. Do not start additional reads.
        if CACHE.is_file() and details:
            wanted = [url for key, (url, _, _) in reversed(list(listings.items()))
                      if url not in dates and key in details]
            dates.update(enrich(wanted))
            print('Impulse employer dates', sum(url in dates for url, _, _ in listings.values()), '/', len(listings))
        jobs = []
        for key, (url, title, location) in listings.items():
            item = details.get(key, {})
            raw = item.get('description')
            description = clean_ws(BeautifulSoup(raw, 'html.parser').get_text(' ')) if isinstance(raw,str) else ''
            jobs.append(Job(company='Impulse Space', title=title, url=url, location=location or None,
                            description=description, description_clean=description, source=self.source,
                            provider_slug=self.slug, run_id=run_id,
                            posted_at=dates.get(url)))
        return jobs
