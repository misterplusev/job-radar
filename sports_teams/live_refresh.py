"""Bounded live refresh for the existing scheduled sports-team pipeline.

Owner: sports-team jobs pipeline. HTTP only; no browsers, agents or notifications.
Successful sources replace only their own observations. Failed sources retain jobs
and their previous last_seen_at. Empty/unrecognized responses never close jobs.
"""
from __future__ import annotations

import json
import os
import re
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from datetime import datetime, timezone
from urllib.parse import urlsplit, parse_qs

import requests
import sys
from pathlib import Path

# Support the existing sports_teams working directory and its standalone tests.
sys.path.append(str(Path(__file__).resolve().parents[1]))
from jobradar.host_policy import TeamworkGate, HostDeferred, is_teamwork
from jobradar.workday_http import WorkdayHTTP, is_workday_read, retry_after_seconds

from providers.base import ConfirmedEmpty
from providers import nba, nfl, teamwork, teamwork_vertical, adp, ultipro, official_ats

MAX_WORKERS = 3
MAX_REQUESTS = 80
SOURCE_SECONDS = 240
SOURCE_ALIASES = {
    'football-jobs/la-rams-careers/la-rams-micro':
        'football-jobs/la-rams-careers/los-angeles-rams',
    'basketball-jobs/warriors/golden-state-warriors-jobs':'basketball-jobs/warriors/golden-state-warriors-careers',
    'baseball-jobs/milwaukeebaseball/milwaukee-brewers-micro':'baseball-jobs/milwaukeebaseball/milwaukee-brewers',
    'hockey-jobs/sharkssports/san-jose-sharks-careers':'hockey-jobs/sharkssports/san-jose-sharks',
}


class BoundedSession(requests.Session):
    def __init__(self, source="sports_teams", *, gate=None, stage="listing"):
        self.gate = gate or TeamworkGate()
        self.stage, self.source = stage, source
        super().__init__()
        self.started = time.monotonic()
        self.calls = 0
        self.workday = WorkdayHTTP(self._request_once, source=source,
                                   deadline=self.started + SOURCE_SECONDS - 5)

    def request(self, method, url, **kwargs):
        # Workday's listing POST is read-only; unrelated POSTs keep their policy.
        if is_workday_read(method, url):
            return self.workday.request(method, url, **kwargs)
        # Retry read-only requests, with the same total source budget and pacing.
        # UKG (UltiPro) boards are read with a POST to .../JobBoardView/LoadSearchResults. It changes nothing on
        # their side, so it is retried like a GET. Without this one dropped connection failed the whole source
        # (4 UKG sources failed that way in run 44385546747 on 2026-11-18).
        retryable = method.upper() in ('GET', 'HEAD') or (
            method.upper() == 'POST' and urlsplit(url).path.endswith('/JobBoardView/LoadSearchResults'))
        for attempt in range(3):
            delay = 2 ** attempt
            try:
                response = self._request_once(method, url, **kwargs)
            except (requests.Timeout, requests.ConnectionError):
                if not retryable or attempt == 2:
                    raise
            else:
                if is_teamwork(url) and response.status_code == 429:
                    return response
                if not retryable or response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                    return response
                if str(response.headers.get("CF-Mitigated", "")).lower() == "challenge":
                    return response
                delay = max(delay, retry_after_seconds(response.headers.get("Retry-After")) or 0)
                if delay > 30 or time.monotonic() + delay >= self.started + SOURCE_SECONDS:
                    # Do not truncate the server's requested wait and hit it again too soon.
                    return response
            time.sleep(delay)

    def _request_once(self, method, url, **kwargs):
        self.calls += 1
        remaining = SOURCE_SECONDS - (time.monotonic() - self.started)
        if self.calls > MAX_REQUESTS or remaining <= 0:
            raise TimeoutError('source request/time budget exceeded')
        return self.gate.request(url, self.stage, lambda: self._send_once(method, url, **kwargs),
                                 deadline=self.started + SOURCE_SECONDS, source=self.source)

    def _send_once(self, method, url, **kwargs):
        remaining = SOURCE_SECONDS - (time.monotonic() - self.started)
        if remaining <= 0:
            raise TimeoutError('source request/time budget exceeded')
        timeout = kwargs.get('timeout', 25)
        if isinstance(timeout, tuple):
            kwargs['timeout'] = tuple(min(float(t), 25, remaining / len(timeout)) for t in timeout)
        else:
            kwargs['timeout'] = min(float(timeout), 25, remaining)
        relay=os.environ.get('TEAMS_SOURCE_RELAY_URL')
        if relay and method.upper()=='GET' and urlsplit(url).netloc=='www.teamworkonline.com':
            original=requests.Request('GET',url,params=kwargs.pop('params',None)).prepare().url
            kwargs['params']={'url':original}
            kwargs['headers']={'Authorization':'Bearer '+os.environ['DISCORD_RELAY_TOKEN']}
            response=super().request(method,relay,**kwargs)
            if response.headers.get('X-Source-URL'):response.url=response.headers['X-Source-URL']
            return response
        return super().request(method, url, **kwargs)


def source_from_row(row):
    url = row.get('url') or row.get('careers_url') or ''
    p = urlsplit(url)
    parts = [x for x in p.path.split('/') if x]
    team, league = row.get('team', ''), row.get('league', '')
    base = {'team': team, 'league': league}
    if p.netloc=='careers.delawarenorth.com' and p.path=='/bruins-jobs/':
        return dict(base,kind='bruins',key='official:bruins',url=url)
    if p.netloc=='www.teamworkonline.com' and len(parts) >= 3:
        path = '/'.join(parts[:3])
        path = SOURCE_ALIASES.get(path,path)
        org_id=parse_qs(p.query).get('employment_opportunity_search[organization_id]',[''])[0]
        return dict(base, kind='teamworkonline', key='tw:' + path + (':org:'+org_id if org_id else ''), path=path,org_id=org_id)
    if p.netloc=='jobs.lever.co' and parts:
        return dict(base,kind='lever',key='lever:'+parts[0],board=parts[0])
    if p.netloc=='jobs.jobvite.com' and parts:
        board=parts[1] if parts[0]=='careers' else parts[0]
        return dict(base,kind='jobvite',key='jobvite:'+board,url=f'https://jobs.jobvite.com/{board}/jobs')
    if p.netloc in ('recruitingbypaycor.com','newton.newtonsoftware.com'):
        cid=parse_qs(p.query).get('clientId',[''])[0]
        if cid:return dict(base,kind='paycor',key='paycor:'+cid,url='https://recruitingbypaycor.com/career/CareerHome.action?clientId='+cid)
    if p.netloc.endswith('.applytojob.com') and p.path.startswith('/apply/jobs'):
        return dict(base,kind='jazzhr',key='jazzhr:'+p.netloc,url=url)
    if p.netloc=='www.tnse.com' and p.path=='/join-our-team/':
        return dict(base,kind='tnse',key='official:tnse',url=url,team='True North Sports & Entertainment')
    if p.netloc=='apply.clearcompany.com':
        return dict(base,kind='clearcompany',key='clearcompany:'+p.path.strip('/'),url=url)
    if p.netloc.endswith(('.aaimtrack.com','.isolvedhire.com')):
        return dict(base,kind='applicantpro',key='applicantpro:'+p.netloc,url=f'https://{p.netloc}/jobs/')
    if p.netloc.endswith('.icims.com') and p.path=='/jobs/search':
        return dict(base,kind='icims',key='icims:'+p.netloc,url=url)
    if p.netloc in ('www.msgknicks.com','www.msgrangers.com'):
        return dict(base,kind='msg',key='official:'+p.netloc,url=f'https://{p.netloc}/jobs/')
    if p.netloc=='bkse.com' and p.path=='/careers':
        return dict(base,kind='bkse',key='official:bkse',url=url)
    if p.netloc=='careers.hireology.com' and parts:
        return dict(base,kind='hireology',key='hireology:'+parts[0],url='https://careers.hireology.com/'+parts[0])
    if p.netloc=='recruit.hirebridge.com':
        cid=parse_qs(p.query).get('cid',[''])[0]
        if cid:return dict(base,kind='hirebridge',key='hirebridge:'+cid,cid=cid,url=url)
    if p.netloc in ('aegworldwide.com','www.aegworldwide.com') and p.path=='/careers/job-search':
        return dict(base,kind='aeg_kings',key='official:aeg_kings',url=url)
    if p.netloc in ('www.paycomonline.net','paycomonline.net'):
        m=re.search(r'/portal/([A-Fa-f0-9]{32})',p.path)
        board=m[1] if m else parse_qs(p.query).get('clientkey',[''])[0]
        if board:return dict(base,kind='paycom',key='paycom:'+board,board=board,url=url)
    if p.netloc.endswith('.bamboohr.com') and parts and parts[0]=='careers':
        return dict(base,kind='bamboohr',key='bamboohr:'+p.netloc,url=f'https://{p.netloc}/careers')
    if p.netloc=='recruiting.paylocity.com' and len(parts)>=4 and parts[2].lower()=='all':
        return dict(base,kind='paylocity',key='paylocity:'+parts[3],url=url)
    if p.netloc=='jobs.dayforcehcm.com' and len(parts)>=3:
        culture='en-US'
        if re.fullmatch(r'[a-z]{2}-[A-Z]{2}',parts[0]):culture=parts[0];parts=parts[1:]
        tenant,board=parts[:2]
        suffix=':'+culture if culture!='en-US' else ''
        return dict(base,kind='dayforce',key=f'dayforce:{tenant}/{board}'+suffix,url=f'https://jobs.dayforcehcm.com/{culture}/{tenant}/{board}')
    if p.netloc.endswith('dayforcehcm.com') and len(parts)>=3 and parts[0]=='CandidatePortal':
        culture,tenant=parts[1:3]
        board=parts[4] if len(parts)>=5 and parts[3].upper()=='SITE' else 'CANDIDATEPORTAL'
        return source_from_row(dict(base,url=f'https://jobs.dayforcehcm.com/{culture}/{tenant}/{board}'))
    if p.netloc.endswith('.myworkdaysite.com') and 'recruiting' in parts:
        i=parts.index('recruiting');tenant,site=parts[i+1:i+3]
        # Same public Workday CXS API, hosted on the explicitly linked site.
        return dict(base,kind='workday',key='wd:'+p.netloc+'/'+tenant+'/'+site,host=p.netloc,tenant=tenant,site=site,
                    public_base=f'https://{p.netloc}/en-US/recruiting/{tenant}/{site}')
    if 'greenhouse.io' in p.netloc and parts:
        board = parts[0]
        return dict(base, kind='greenhouse', key='gh:' + board, board=board)
    if 'myworkdayjobs.com' in p.netloc and parts:
        site = parts[1] if re.fullmatch(r'[a-z]{2}-[A-Z]{2}', parts[0]) and len(parts) > 1 else parts[0]
        if site.lower() == 'job':
            return None  # Old snapshots omitted the Workday site; use registry below.
        tenant = p.netloc.split('.')[0]
        return dict(base, kind='workday', key='wd:' + p.netloc + '/' + site,
                    host=p.netloc, tenant=tenant, site=site)
    if ('ultipro.com' in p.netloc or 'ultipro.ca' in p.netloc or p.netloc.endswith('.rec.pro.ukg.net')) and len(parts) >= 3 and parts[1] == 'JobBoard':
        return dict(base, kind='ultipro', key='ukg:' + p.netloc + '/' + '/'.join(parts[:3]),
                    host=p.netloc, company_id=parts[0], board_guid=parts[2])
    if 'adp.com' in p.netloc:
        cid = parse_qs(p.query).get('cid', [''])[0]
        if cid:
            ccid=parse_qs(p.query).get('ccId',['19000101_000001'])[0]
            return dict(base, kind='adp', key='adp:' + cid+(':'+ccid if ccid!='19000101_000001' else ''), cid=cid,ccid=ccid)
    return None


def build_sources(pt):
    # Same organization registry model as robotics/tech/sportsbook. Never turn
    # an old job URL or a broad league search into a new production source.
    registry=json.loads((pt.ROOT/'sources.json').read_text(encoding='utf-8'))
    teams=json.loads((pt.ROOT/'official_careers_registry.json').read_text(encoding='utf-8'))
    allowed={key for team in teams for key in team['source_keys']}
    sources={s['key']:s for s in registry if s['key'] in allowed}
    missing=allowed-sources.keys()
    if missing:raise ValueError('Official team source configuration missing: '+', '.join(sorted(missing)))
    # The teams the registry lists each careers site for, in registry order. Most sites belong to one team;
    # four belong to an owner of two (Maple Leafs and Raptors, Nuggets and Avalanche, Wizards and Capitals,
    # Saints and Pelicans). pipeline_local.ingest uses this when the site names the owner instead of a team.
    owners={}
    for team in teams:
        for key in team['source_keys']:
            if team.get('team'):
                owners.setdefault(key,[]).append({'league':team.get('league') or '','team':team['team']})
    for key,source in sources.items():
        source['registered_teams']=owners.get(key,[])
    return sources


def retired_replacements(pt):
    teams=json.loads((pt.ROOT/'official_careers_registry.json').read_text(encoding='utf-8'))
    return {route['source_key']:route['replacement_source_key'] for team in teams
            for route in team.get('retired_routes',[]) if route.get('status')=='retired'}


def fetch_source(source, *, gate=None):
    start = time.monotonic()
    try:
        observed_at = None
        confirmed_empty = False
        with BoundedSession(source["key"], gate=gate) as client:
            kind = source['kind']
            if kind in official_ats.SCRAPERS:
                jobs=official_ats.SCRAPERS[kind](source,client)
            elif kind == 'teamworkonline':
                jobs = teamwork.scrape_org(teamwork.TeamWorkOrg(source['league'], source['team'], source['path'], source.get('org_id','')), session=client)
            elif kind == 'nba':
                jobs = nba.scrape(session=client)
                confirmed_empty = len(jobs)==0  # only possible with an explicit stable total of zero
            elif kind == 'ultipro':
                jobs = ultipro.scrape(source['league'], source['team'], source['company_id'], source['board_guid'], host=source['host'], session=client)
            elif kind == 'adp':
                jobs = adp.scrape(source['league'], source['team'], source['cid'], session=client,ccid=source.get('ccid','19000101_000001'))
            elif kind == 'official_links':
                from bs4 import BeautifulSoup
                response=client.get(source['url']);response.raise_for_status()
                soup=BeautifulSoup(response.text,'html.parser')
                jobs=[]
                for link in soup.find_all('a',href=True):
                    if urlsplit(link['href']).netloc=='career4.successfactors.com' and 'jobId=' in link['href']:
                        jobs.append(dict(title=link.get_text(' ',strip=True),url=link['href'],platform='successfactors'))
                if not jobs:raise ValueError('Official careers page has no recognized job links')
            elif kind == 'greenhouse':
                response = client.get(f'https://boards-api.greenhouse.io/v1/boards/{source["board"]}/jobs', params={'content': 'true'})
                response.raise_for_status()
                data = response.json()
                if not isinstance(data.get('jobs'), list):
                    raise ValueError('missing Greenhouse jobs array')
                listings = data['jobs']
                expected = (data.get('meta') or {}).get('total')
                if expected is not None and (type(expected) is not int or expected != len(listings)):
                    raise ValueError('Incomplete Greenhouse inventory')
                if len({row.get('absolute_url') for row in listings}) != len(listings):
                    raise ValueError('Duplicate Greenhouse job URL')
                jobs = [dict(title=j.get('title'), url=j.get('absolute_url'), location=(j.get('location') or {}).get('name'),
                             description=j.get('content'), posted_at=j.get('first_published')) for j in data['jobs']]
                confirmed_empty = (len(jobs) == 0 and type(expected) is int and expected == 0)
            elif kind == 'workday':
                from jobradar.workday_snapshot import board_detail as snapshot_board
                from jobradar.workday_identity import canonical_path
                from jobradar.providers.workday import posted_from_relative
                snapshot = snapshot_board(source['host'], source['tenant'], source['site'])
                if snapshot is not None:
                    observed_at, postings, snapshot_meta = snapshot
                    public_base = source.get('public_base') or f'https://{source["host"]}/{source["site"]}'
                    jobs = [dict(title=p['title'], url=public_base + p['externalPath'],
                                 location=p.get('locationsText'),posted_at=posted_from_relative(p.get('postedOn'),observed_at)) for p in postings]
                    confirmed_empty = bool(snapshot_meta.get('empty_confirmed')) and len(jobs) == 0
                else:
                    observed_at=datetime.now(timezone.utc).isoformat()
                    jobs, seen = [], set()
                    total=None
                    for offset in range(0, 1000, 20):
                        response = client.post(f'https://{source["host"]}/wday/cxs/{source["tenant"]}/{source["site"]}/jobs',
                                               json={'appliedFacets': {}, 'limit': 20, 'offset': offset, 'searchText': ''})
                        response.raise_for_status()
                        data = response.json()
                        if not isinstance(data.get('jobPostings'), list) or 'total' not in data:
                            raise ValueError('missing Workday jobPostings array or total')
                        count=int(data['total'])
                        # CXS returns the total on page one; some tenants return 0
                        # on later pages even when that page contains jobs (Mets).
                        if total is not None and count not in (0,total):raise ValueError('Workday total changed during pagination')
                        if total is None:total=count
                        batch = data['jobPostings']
                        for j in batch:
                            path = j.get('externalPath')
                            if not canonical_path(path) or canonical_path(path) in seen:
                                raise ValueError('missing or repeated Workday job path')
                            seen.add(canonical_path(path))
                            public_base=source.get('public_base') or f'https://{source["host"]}/{source["site"]}'
                            jobs.append(dict(title=j.get('title'), url=public_base+path, location=j.get('locationsText'),posted_at=posted_from_relative(j.get('postedOn'),observed_at)))
                        if len(jobs) == total:
                            break
                        if not batch or len(jobs)>total:
                            raise ValueError('incomplete Workday pagination')
                    else:
                        raise ValueError('Workday pagination cap reached')
                    confirmed_empty = (len(jobs) == 0 and total == 0)
            else:
                raise ValueError('unsupported provider')
        observed_at = observed_at or datetime.now(timezone.utc).isoformat()
        rows = []
        for job in jobs:
            row = dict(job) if isinstance(job, dict) else asdict(job)
            if not str(row.get('title') or '').strip() or not str(row.get('url') or '').strip():
                raise ValueError('source returned a job without title or URL')
            team=row.get('team') or source['team']
            league=row.get('league') or source['league']
            if source['kind']=='teamworkonline':
                import publish_teams as labels
                for key,meta in labels.LOGO_MAP.items():
                    if labels._norm(team) in (labels._norm(key.partition(':')[2]),labels._norm(meta.get('espn_name'))):
                        league=key.partition(':')[0];break
            row.update(league=league, team=team, platform=row.get('platform') or source['kind'], source_id=source['key'], scraped_at=observed_at,
                       registered_teams=source.get('registered_teams') or [])
            row['description'] = row.get('description') or row.get('description_clean') or ''
            rows.append(row)
        if not rows and isinstance(jobs, ConfirmedEmpty):
            confirmed_empty = True
        if not rows and not confirmed_empty:
            return {'source': source, 'rows': [], 'status': 'empty_unverified',
                    'observed_at': observed_at, 'duration_ms': int((time.monotonic() - start) * 1000),
                    'error': 'source returned zero postings without explicit empty confirmation', 'confirmed_empty': False}
        return {'source': source, 'rows': rows, 'status': 'success',
                'observed_at': observed_at, 'duration_ms': int((time.monotonic() - start) * 1000),
                'error': None, 'confirmed_empty': confirmed_empty}
    except Exception as exc:
        response = getattr(exc, "response", None)
        status = getattr(response, "status_code", None)
        transport = {"attempted": True, "stage": "listing", "decision": "error"}
        if isinstance(exc, HostDeferred):
            transport = exc.receipt
        elif status is not None:
            transport.update(cause_http=status, host=urlsplit(getattr(response, "url", "") or "").hostname,
                             decision="refused" if status in (403,429) else "http_error")
        elif isinstance(exc, requests.ConnectionError):
            transport["decision"] = "dns" if "NameResolutionError" in str(exc) else "connection"
        elif "previous employer retry deadline" in str(exc):
            transport.update(decision="deferred", attempted=False)
        message = f"{type(exc).__name__}: {exc}"[:500]
        if status is not None or isinstance(exc, requests.RequestException):
            message = f"{type(exc).__name__}: {transport['decision']} HTTP {status or 'unknown'}"
        return {"source": source, "rows": [], "status": "error", "confirmed_empty": False,
                "observed_at": datetime.now(timezone.utc).isoformat(), "transport": transport,
                "duration_ms": int((time.monotonic() - start) * 1000), "error": message}


def collect(pt, *, gate=None):
    from jobradar import employer
    sources = build_sources(pt)
    gate = gate or TeamworkGate()
    observations = employer.observe("teams", gate=gate)
    checks = {}
    discovery=[{'mode':'organization_careers_registry','sources':len(sources),'status':'success'}]
    print(f'[SOURCES] {len(sources)} registered organization career boards',flush=True)
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        results=[]
        futures=[pool.submit(fetch_source,s,gate=gate) for s in sources.values()]
        for future in as_completed(futures):
            result=future.result()
            key=result["source"]["key"]
            check = employer.verify(key, observations, result["rows"], result["status"] == "success",
                                    empty=result.get("confirmed_empty") is True,
                                    native=result["source"]["kind"] == "official_links")
            if "transport" in result:
                check["transport"] = result["transport"]
            check['collection']=result['status']
            check['checked_at']=result.get('observed_at')
            result["employer"] = checks[key] = check
            if check["changed"]:
                result.update(status="error", rows=[], error="Official career route changed or missing")
            results.append(result)
            print(f'[SOURCE] {result["source"]["key"]}: {result["status"]} {len(result["rows"])} jobs',flush=True)
    summary = employer.summary(checks)
    discovery.append(dict(mode="current_employer_pages", status="degraded" if summary["held"] else "success",
                          **summary))
    return results, discovery


def may_close(result):
    return (result["status"] == "success" and
            result.get("employer", {}).get("closure_authority") is True)


UKG_JOB = re.compile(r'^https://([^/]+)/([^/]+)/JobBoard/([0-9a-fA-F-]{36})/OpportunityDetail\?opportunityId=([0-9a-fA-F-]{36})$')


def one_row_per_ukg_job(con, results):
    """Keep a UKG job under one job board only. Returns the number of rows dropped.

    One employer account can have several job boards (Buffalo's account HOC10001BFLO has 7: 3 registered to
    the Bills, 4 to the Sabres) and lists one job on more than one of them. The link holds the board id, and a
    stored job is identified by its link, so the same job was stored once per board (12 jobs on 2026-11-19).
    The job is the pair (employer account, opportunityId). It stays with the board it is already stored under;
    a job never stored goes to the first board, in key order, that lists it. Its row is dropped from the other
    boards' results, so a copy stored under another board loses its sighting and is closed by the normal rule.
    """
    def parts(url):
        m = UKG_JOB.match(url or '')
        return m and ((m.group(1).lower(), m.group(2).upper(), m.group(4).lower()),
                      f'ukg:{m.group(1)}/{m.group(2)}/JobBoard/{m.group(3)}')
    succeeded = {r['source']['key'] for r in results if may_close(r)}
    stored, listed = {}, {}
    if con.execute("select 1 from sqlite_master where type='table' and name='team_jobs'").fetchone():
        for (url,) in con.execute("select url from team_jobs where is_active=1 and url like '%/JobBoard/%opportunityId=%'"):
            found = parts(url)
            if found:
                stored.setdefault(found[0], set()).add(found[1])
    for result in results:
        if result['status'] == 'success':
            for row in result['rows']:
                found = parts(row.get('url'))
                if found:
                    listed.setdefault(found[0], set()).add(result['source']['key'])
    owner = {}
    for job, boards in listed.items():
        held = stored.get(job, set())
        # a board that failed this run keeps the job it holds; otherwise a board that holds it and still lists it
        keeps = sorted(b for b in held if b not in succeeded) or sorted(held & boards) or sorted(boards)
        owner[job] = keeps[0]
    dropped = 0
    for result in results:
        if result['status'] != 'success':
            continue
        kept = [row for row in result['rows']
                if not parts(row.get('url')) or owner[parts(row['url'])[0]] == result['source']['key']]
        dropped += len(result['rows']) - len(kept)
        result['rows'] = kept
    if dropped:
        print(f'[SOURCES] {dropped} UKG rows dropped: the same job is listed on another board of the same employer', flush=True)
    return dropped


def apply_results(con, results, pipeline, retired_sources=None, registered_sources=None):
    con.execute('create table if not exists team_job_observations (source_id text not null,url text not null,is_active integer not null default 1,observed_at text,primary key(source_id,url))')
    for result in results:
        if (result.get('status') == 'success' and not result.get('rows')
                and result.get('confirmed_empty') is not True):
            result['status'] = 'empty_unverified'
            result['error'] = result.get('error') or 'source returned zero postings without explicit empty confirmation'
    one_row_per_ukg_job(con, results)
    columns = {r[1] for r in con.execute('pragma table_info(team_jobs)')}
    if 'source_id' not in columns:
        con.execute('alter table team_jobs add column source_id text')
    # Bootstrap only legacy rows with no observation history. Re-inferring a
    # source from every URL creates phantom active copies of cross-listed jobs.
    for row in con.execute('''select id,team,league,url,is_active,last_seen_at from team_jobs j
                             where not exists(select 1 from team_job_observations o where o.url=j.url)''').fetchall():
        source = source_from_row(dict(zip(('id','team','league','url','is_active','last_seen_at'), row)))
        if source:
            key = 'nba:league' if source['key'].startswith('wd:nba.') else source['key']
            con.execute('update team_jobs set source_id=? where id=?', (key, row[0]))
            con.execute('insert or ignore into team_job_observations(source_id,url,is_active,observed_at) values(?,?,?,?)', (key,row[3],row[4],row[5]))
    # Historical inferred rows have no observation timestamp. A real source
    # receipt supersedes them; retain the records as inactive for cloud upsert.
    if results and all(may_close(r) for r in results):
        con.execute('''update team_job_observations set is_active=0 where observed_at is null
                   and exists(select 1 from team_job_observations actual
                              where actual.url=team_job_observations.url and actual.observed_at is not null)''')
    new = updated = closed = 0
    succeeded = {}
    for result in results:
        source, status = result['source'], result['status']
        if status == 'success':
            if source.get('kind') == 'workday':
                latest = con.execute('select max(observed_at) from team_job_observations where source_id=?',
                                     (source['key'],)).fetchone()[0]
                if latest and datetime.fromisoformat(latest) >= datetime.fromisoformat(result['observed_at']):
                    # A replay or an older observation cannot close or reopen a newer job.
                    continue
            n, u = pipeline.ingest(con, result['rows'], record_runs=False)
            new += n; updated += u
            urls = {r['url'] for r in result['rows']}
            if may_close(result):
                succeeded[source["key"]] = result["observed_at"]
                for old,new_path in SOURCE_ALIASES.items():
                    if source['key']=='tw:'+new_path:
                        con.execute('delete from team_job_observations where source_id=?',('tw:'+old,))
                con.execute('update team_job_observations set is_active=0,observed_at=? where source_id=?', (result['observed_at'], source['key']))
            for url in urls:
                con.execute('update team_jobs set source_id=? where url=?', (source['key'], url))
                con.execute('insert into team_job_observations(source_id,url,is_active,observed_at) values(?,?,1,?) on conflict(source_id,url) do update set is_active=1,observed_at=excluded.observed_at', (source['key'],url,result['observed_at']))
        con.execute('insert into team_job_scrape_runs(source,platform,status,job_count,duration_ms,error_summary,created_at) values(?,?,?,?,?,?,?)',
                    (source['key'], source['kind'], status, len(result['rows']), result['duration_ms'], result['error'], result['observed_at']))
    for retired,replacement in (retired_sources or {}).items():
        if replacement in succeeded:
            con.execute('update team_job_observations set is_active=0,observed_at=? where source_id=?',
                        (succeeded[replacement],retired))
    # A source that is no longer registered can never report again, so its last sighting must not keep a
    # job open forever. On 2026-11-10 the registry moved to the teams' own career sites; 73 older sources
    # stopped running and by 2026-11-18 had left 629 of 2,080 jobs marked active with nothing checking them.
    # A job that a registered source still lists stays open through that source's observation.
    if registered_sources and set(registered_sources) <= succeeded.keys():
        # A retired source whose replacement has not reported yet keeps its sightings (the rule just above).
        waiting = {old for old, new in (retired_sources or {}).items() if new not in succeeded}
        keys = sorted(set(registered_sources) | waiting)
        con.execute('update team_job_observations set is_active=0 where is_active=1 and source_id not in ('
                    + ','.join('?' * len(keys)) + ')', keys)
    # A cross-listed job closes only after all owners retire it. Do not sweep
    # unrelated inactive observations just because another employer succeeded.
    if not succeeded:
        con.commit()
        return new, updated, 0
    owners = set(succeeded) | {k for k, v in (retired_sources or {}).items() if v in succeeded}
    authority = '1' if registered_sources and set(registered_sources) <= succeeded.keys() else (
        'o.source_id in (' + ','.join('?' for _ in owners) + ')')
    args = () if authority == '1' else tuple(sorted(owners))
    cur = con.execute(f'''update team_jobs set is_active=0,closed_at=? where is_active=1
                         and exists (select 1 from team_job_observations o where o.url=team_jobs.url and {authority})
                         and not exists (select 1 from team_job_observations o where o.url=team_jobs.url and o.is_active=1)''',
                      (pipeline.now(), *args))
    closed = cur.rowcount
    con.commit()
    return new, updated, closed
