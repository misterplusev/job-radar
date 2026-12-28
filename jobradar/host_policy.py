"""A per-cycle TeamWork gate shared by discovery, listing and detail readers."""
from threading import Lock
from time import monotonic, sleep, time
from urllib.parse import urlsplit

from .workday_http import retry_after_seconds


def is_teamwork(url):
    return urlsplit(url).hostname in {"www.teamworkonline.com", "teamworkonline.com"}


class HostDeferred(RuntimeError):
    def __init__(self, receipt):
        super().__init__("TeamWork read deferred after recorded refusal")
        self.receipt = dict(receipt, attempted=False, decision="deferred")


class TeamworkGate:
    def __init__(self):
        self.lock = Lock()
        self.stop = None
        self.denied = {}
        self.next_read = 0.0

    def request(self, url, stage, send, *, deadline=None, source=None):
        if not is_teamwork(url):
            return send()
        origin = urlsplit(url)
        path = origin.path.rstrip("/")
        org = path.rsplit("/", 1)[0] if stage == "detail" else path
        with self.lock:
            hold = self.stop or self.denied.get(org)
            if hold:
                raise HostDeferred(hold)
            wait = max(0.0, self.next_read - monotonic())
            if deadline is not None and monotonic() + wait >= deadline:
                raise TimeoutError("TeamWork request deadline")
            if wait:
                sleep(wait)
            self.next_read = monotonic() + 2
            response = send()
            code = response.status_code
            challenged = str(response.headers.get("CF-Mitigated", "")).lower() == "challenge"
            # A soft denial can also be a 200 challenge page. Inspect only
            # buffered listing bodies, never drain an unrelated stream.
            if not challenged and stage == "listing" and code == 200:
                import re
                body = getattr(response, "content", b"")
                if isinstance(body, bytes):
                    challenged = bool(re.search(
                        br'<title[^>]*>\s*(?:Just a moment|Access denied|Attention required|Robot Check)|id=["\x27]challenge-form["\x27]',
                        body[:65536], re.I))
            if challenged or code in (403, 429):
                retry = retry_after_seconds(response.headers.get("Retry-After"))
                now = time()
                receipt = dict(host=origin.hostname, cause_source=source or path,
                               stage=stage, cause_http=code, refused_at=now,
                               retry_not_before=now + retry if retry else None,
                               reason="challenge" if challenged else "refused")
                self.denied[org] = receipt
                if challenged or code == 429 or retry or len(self.denied) >= 2:
                    self.stop = receipt
                if challenged:
                    response.close()
                    exc = HostDeferred(receipt)
                    exc.receipt.update(attempted=True, decision="challenge")
                    raise exc
            return response
