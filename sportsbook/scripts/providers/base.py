from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Protocol


class ConfirmedEmptyJobs(list):
    """Only an explicitly validated, complete employer response may return this marker."""
    confirmed_empty = True


class SourceBlocked(RuntimeError):
    """The employer's site refused the request (bot check or access denied).

    Nothing is known about the board this run: its stored jobs stay open with the time they were last
    verified, and the source is recorded as "blocked", not as a failed scrape. The run is only degraded
    when the last successful read of that source is too old (provider_runner.BLOCKED_STALE_HOURS).
    """
    source_blocked = True


@dataclass
class Job:
    company: str
    title: str
    url: str
    location: Optional[str]
    description_raw: str
    description_clean: str
    description: str
    is_active: bool = True
    ats: Optional[str] = None
    posted_at: Optional[str] = None
    detail_unavailable: bool = False
    employer_index: bool = False
    detail_cached: bool = False
    detail_refresh_deferred: bool = False
    workday_listing_signature: str = ""


class Provider(Protocol):
    company: str

    def scrape(self) -> List[Job]:
        ...

