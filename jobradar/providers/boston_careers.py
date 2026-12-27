"""Boston Dynamics' public employer search. Workday links are identities, not detail responses."""
import re
import time

from bs4 import BeautifulSoup

from ..models import Job,clean_ws
from .workday import valid_path

ORIGIN = "https://bostondynamics.com"
LINK = "https://bostondynamics.wd1.myworkdayjobs.com/Boston_Dynamics"
SIZE = 20


class CorporateIndexUnavailable(ValueError):
    """The initial public response has no recognizable careers markup."""


def pages(markup, *, initial=False):
    soup = BeautifulSoup(markup, "html.parser")
    labels = soup.select(".Careers-pagination__mobile")
    if initial and not labels and not soup.select('[class*="Careers-"], a[href*="myworkdayjobs.com"]'):
        if re.search(r"captcha|access denied|request blocked|cf-chl-|attention required|just a moment|challenge-platform|verify you are human|too many requests", markup, re.I):
            raise ValueError("Corporate access refusal")
        raise CorporateIndexUnavailable("No corporate job index in initial response")
    match = re.fullmatch(r"Page 1 of (\d+)",clean_ws(labels[0].get_text(" ",strip=True))) if len(labels)==1 else None
    if not match or not 1 <= int(match[1]) <= 20:
        raise ValueError("Missing or over-budget employer page count")
    return int(match[1])


def parse(page, final):
    cards = BeautifulSoup(page,"html.parser").find_all("li")
    if not (1 <= len(cards) <= SIZE) or (not final and len(cards) != SIZE):
        raise ValueError("Incomplete employer result page")
    rows = []
    for card in cards:
        links = card.select("a.Careers-title[href]")
        if len(links)!=1:
            raise ValueError("Missing or duplicate corporate job link")
        a = links[0]
        url = a["href"]
        title = clean_ws(a.get_text(" ",strip=True))
        if not url.startswith(LINK) or not valid_path(url[len(LINK):]) or not title:
            raise ValueError("Unknown Boston Dynamics job identity")
        req = re.search(r"_(R[0-9]+)(?:-\d+)?/?$",url)
        if not req:
            raise ValueError("Missing requisition")
        loc = card.select_one(".Careers-location")
        rows.append((req[1],title,url,clean_ws(loc.get_text(" ",strip=True)) if loc else None))
    return rows


def collect(run_id, session, sleep=time.sleep):
    # Same public search and pagination as the unfiltered Careers page.
    def search(action,n=1):
        sleep(0.65)
        r = session.post(ORIGIN+"/wp-admin/admin-ajax.php",timeout=12,allow_redirects=False,
                         data=dict(action=action,searchTerm="",location="",timeType="",jobType="",jobFamily="",paged=n))
        r.raise_for_status()
        if r.status_code != 200:
            raise ValueError("Employer search redirected")
        return r.text
    total = pages(search("filteringPagination"), initial=True)
    seen, jobs = set(), []
    for n in range(1,total+1):
        batch = parse(search("filteringCareers",n), n==total)
        if n==1:
            first = batch
        for req,title,url,location in batch:
            if req in seen:
                raise ValueError("Repeated corporate requisition")
            seen.add(req)
            jobs.append(Job(company="Boston Dynamics",title=title,url=url,location=location,
                            source="workday",provider_slug="bostondynamics",run_id=run_id+":corporate"))
    if pages(search("filteringPagination")) != total or first != parse(search("filteringCareers"),total==1):
        raise ValueError("Corporate search changed during pagination")
    return jobs
