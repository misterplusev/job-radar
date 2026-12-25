"""Impulse Space publishes its jobs on its own site and delegates details to Pinpoint."""
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
from ..models import Job, clean_ws
from .base import Provider, http_get


class PinpointProvider(Provider):
    source = 'pinpoint'

    def fetch(self, run_id):
        if self.slug != 'impulsespace':
            raise ValueError('Unrecognized Pinpoint employer')
        data = http_get('https://impulsespace.pinpointhq.com/postings.json', retries=0).json()
        if not isinstance(data, dict) or not isinstance(data.get('data'), list) or not data['data']:
            raise ValueError('Missing or unconfirmed Pinpoint inventory')
        seen, jobs = set(), []
        for item in data['data']:
            title = clean_ws(item.get('title'))
            url = item.get('url') or ''
            address = urlsplit(url)
            if (not title or address.scheme != 'https' or address.netloc != 'impulsespace.pinpointhq.com'
                    or not address.path.startswith('/postings/') or address.path in seen):
                raise ValueError('Malformed, duplicate or foreign Impulse Space posting')
            seen.add(address.path)
            location = item.get('location') or {}
            label = location.get('name') if isinstance(location, dict) else location
            description = clean_ws(BeautifulSoup(item.get('description') or '', 'html.parser').get_text(' '))
            jobs.append(Job(company='Impulse Space', title=title, url=url, location=label or None,
                            description=description, description_clean=description, source=self.source,
                            provider_slug=self.slug, run_id=run_id,
                            posted_at=item.get('published_at') or item.get('publishedAt') or None))
        return jobs
