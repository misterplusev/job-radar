"""Approval-gated one-browser, cloud-only full Workday listing verification.

Uses normal website pagination buttons; never solves a challenge or replays cookies.
No database or notification code. Does not claim complete job-detail enrichment.
"""
import datetime as dt,importlib.util,json,os,subprocess,time
from pathlib import Path
from urllib.parse import urlsplit

class IncompleteListing(RuntimeError):pass


def refused(item, phase, status, retry_after=None, challenge=False, offset=None):
    # The hosted job invokes this file by path, outside the package.
    import sys
    root = str(Path(__file__).resolve().parents[2])
    if root not in sys.path:
        sys.path.insert(0, root)
    from jobradar.workday_cooldown import refusal_deadline
    kind = "access_challenge" if challenge else "access_refused"
    when = time.time()
    item.update(failure_class=kind, refusal_phase=phase, refused_at=when,
                retry_after=retry_after,
                retry_not_before=refusal_deadline(retry_after, kind, when))
    if phase == "listing":
        item.update(listing_status=status, listing_offset=offset)


class Listing:
    def __init__(self):self.total=None;self.rows=[];self.paths=set();self.pages=0;self.skipped=0;self.skipped_rows=[]
    @property
    def complete(self):return self.total is not None and len(self.rows)+self.skipped==self.total
    def accept(self,data,offset):
        if self.complete:raise IncompleteListing('Unexpected page after complete listing')
        if not isinstance(data,dict) or not isinstance(data.get('jobPostings'),list):raise IncompleteListing('Invalid listing shape')
        total=data.get('total');rows=data['jobPostings']
        if type(total) is not int or not 0<=total<=5000:raise IncompleteListing('Invalid or over-budget advertised total')
        if offset!=len(self.rows)+self.skipped:raise IncompleteListing('Unexpected page offset')
        if self.total is None:self.total=total
        elif total not in (0,self.total):raise IncompleteListing('Advertised total changed')
        if not rows and len(self.rows)+self.skipped<self.total:raise IncompleteListing('Empty page before advertised total')
        fresh=[];kept=[];bad=0;lost=[]
        for row in rows:
            if not isinstance(row,dict):raise IncompleteListing('Invalid posting')
            path=row.get('externalPath');title=row.get('title')
            # A posting the employer published without a title or job path is skipped and counted. It used to fail
            # its board, and one failed board fails the whole 19-board collection (run 44407253462: one Hard Rock row).
            # What still identifies it (job path, requisition fields) is kept so seal.py can carry the posting over
            # from the previous listing; otherwise the next run of every scraper would close a job that is still listed.
            if not isinstance(path,str) or not path.startswith('/job/') or not isinstance(title,str) or not title.strip():
                bad+=1;fields=row.get('bulletFields')
                lost.append({'externalPath':path if isinstance(path,str) and path.startswith('/job/') else None,
                             'bulletFields':fields if isinstance(fields,list) and all(isinstance(f,str) for f in fields) else None})
                continue
            if path in self.paths or path in fresh:raise IncompleteListing('Repeated posting across pages')
            fresh.append(path);kept.append(row)
        if len(self.rows)+self.skipped+len(rows)>self.total:raise IncompleteListing('Rows exceed advertised total')
        if self.skipped+bad>max(3,self.total//50):raise IncompleteListing('Too many postings without a title or job path')
        self.paths.update(fresh);self.rows.extend(kept);self.skipped+=bad;self.skipped_rows.extend(lost);self.pages+=1
        if self.pages>250:raise IncompleteListing('Page cap exceeded')

def challenged(text):
    text=text.lower()
    return ('security check' in text and 'enable javascript and cookies' in text) or any(s in text for s in ('verify you are human','request is being verified'))

def unavailable(text):
    body = " ".join(text.lower().split())
    return ("workday is currently unavailable" in body or
            ("experiencing a service interruption" in body and "workday" in body))


def acceptance_ok(report,expected):
    return (len(report['sources'])==expected and all(s['complete'] for s in report['sources'])
            and report['cleanup']['passed'] and report['cleanup']['remaining_owned_processes']==0
            and report['browser_count']==1 and report['production_writes']==0 and report['discord_sends']==0)

def selection(catalog, value):
    ids = {r["id"] for r in catalog}
    if not value:
        return ids
    requested = set(value.split(","))
    if not requested <= ids:
        raise ValueError("Workday source outside approved catalog")
    return requested


def deferred_hosts(value, catalog, now):
    data=json.loads(value)
    allowed={row["host"] for row in catalog}
    if not isinstance(data,dict) or not set(data)<=allowed or any(type(t) not in (int,float) or not 0<t<253402300800 for t in data.values()):
        raise ValueError("Invalid Workday deadline receipt")
    return {host for host,t in data.items() if t>now}


def main():
    assert os.environ.get('CLOUD_BROWSER_FULL_COLLECTION_APPROVED')=='true','Separate explicit approval required; first compatibility session has ended'
    assert os.environ.get('GITHUB_ACTIONS')=='true' and os.name=='nt','GitHub-hosted Windows only'
    assert not any(os.environ.get(k) for k in ('SUPABASE_SERVICE_ROLE_KEY','DISCORD_WEBHOOK_JOBS'))
    import psutil
    from playwright.sync_api import sync_playwright
    root=Path(__file__).resolve().parent
    spec=importlib.util.spec_from_file_location('guard',root/'20261019_runaway_guard_v1_0_0.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
    state=guard.guard_before_agent('workday-full-listing-verification')
    if not state['ok']:raise SystemExit(state['reason'])
    catalog=json.loads((root/'full-browser-catalog.json').read_text())
    assert len(catalog)==19
    deferred=deferred_hosts(os.environ['WORKDAY_HOST_DEADLINES'],catalog,time.time())
    requested=selection(catalog, os.environ.get("WORKDAY_SOURCE_IDS",""))
    out=Path('proof/workday-full-listings');out.mkdir(parents=True,exist_ok=True)
    started=time.monotonic();deadline=started+900;requests_count=[0];owned=[];browser=None;blocked=set()
    report={'at':dt.datetime.now(dt.timezone.utc).isoformat(),'scope':'Complete official listing identities; detail enrichment and production persistence NOT tested','browser_count':0,'production_writes':0,'discord_sends':0,'sources':[]}
    try:
        with sync_playwright() as p:
            before={proc.pid for proc in psutil.Process().children(recursive=True)}
            browser=p.chromium.launch(headless=True);report['browser_count']=1
            owned=[proc for proc in psutil.Process().children(recursive=True) if proc.pid not in before]
            context=browser.new_context();page=context.new_page()
            def route(r):
                requests_count[0]+=1
                if requests_count[0]>2000 or time.monotonic()>deadline:r.abort()
                else:r.continue_()
            page.route('**/*',route)
            for index,source in enumerate(catalog):
                item={**source,'complete':False};listing=Listing();responses=[];begin=time.monotonic();source_deadline=min(deadline,begin+180)
                if source['id'] not in requested:
                    item['skipped_by_plan']=True
                    report['sources'].append(item)
                    continue
                if source['host'] in deferred:
                    item.update(failure_class='cooldown',error='Persisted provider retry deadline has not elapsed')
                    report['sources'].append(item)
                    continue
                if source['host'] in blocked:
                    cause = next(e for e in report['sources'] if e['host'] == source['host'] and e.get('refused_at'))
                    item.update(failure_class='cooldown', cause_source=cause['id'],
                                retry_not_before=cause['retry_not_before'],
                                error='Host held after earlier refusal in this run')
                    report['sources'].append(item)
                    continue
                endpoint=f"/wday/cxs/{source['tenant']}/{source['site']}/jobs"
                def capture(response):
                    if urlsplit(response.url).netloc==source['host'] and urlsplit(response.url).path==endpoint and response.request.method=='POST':
                        record={'status':response.status,'retry_after':response.headers.get('retry-after'),'challenge':response.headers.get('cf-mitigated')=='challenge'}
                        try:
                            record['offset'] = response.request.post_data_json.get('offset')
                            record['data'] = response.json()
                        except Exception:record['error']='Non-JSON listing response'
                        responses.append(record)
                def next_response(cursor):
                    until=min(source_deadline,time.monotonic()+25)
                    while len(responses)<=cursor and time.monotonic()<until:
                        page.wait_for_timeout(200)
                        body = page.locator('body').inner_text(timeout=3000)
                        if unavailable(body):
                            item['failure_class']='service_interruption'
                            raise IncompleteListing('Workday service interruption, no inventory established')
                        if challenged(body):
                            refused(item, 'page', None, challenge=True)
                            blocked.add(source['host']);raise IncompleteListing('Browser security challenge; no interaction or retry')
                    if len(responses)<=cursor:raise IncompleteListing('No native listing response before deadline')
                    record=responses[cursor]
                    if record['status'] in (403,429) or record['challenge']:
                        refused(item, 'listing', record['status'], record.get('retry_after'), record['challenge'], record.get('offset'))
                        blocked.add(source['host'])
                        raise IncompleteListing('Official listing refused access; no interaction or retry')
                    if record['status']!=200 or record.get('error'):raise IncompleteListing(f"Native listing HTTP{record['status']} or invalid JSON")
                    return record
                page.on('response',capture)
                try:
                    if time.monotonic()>deadline or requests_count[0]>=2000:raise IncompleteListing('Global budget exhausted')
                    response=page.goto(source['url'],wait_until='domcontentloaded',timeout=35000)
                    item['page_status']=response.status if response else None
                    if response and (response.status in (403,429) or response.headers.get('cf-mitigated') == 'challenge'):
                        blocked.add(source['host'])
                        refused(item, 'page', response.status, response.headers.get('retry-after'),
                                challenge=response.headers.get('cf-mitigated') == 'challenge')
                        raise IncompleteListing(f'Official board returned HTTP {response.status}, no retry')
                    if response and response.status >= 400:
                        item['failure_class']='page_error'
                        raise IncompleteListing(f'Official board HTTP {response.status}')
                    cursor=0
                    while True:
                        if time.monotonic()>=source_deadline:raise IncompleteListing('Source deadline exhausted')
                        record=next_response(cursor);listing.accept(record['data'],record['offset']);cursor+=1
                        if listing.complete:break
                        button=page.get_by_role('button',name='next',exact=True)
                        if not button.is_enabled():raise IncompleteListing('Next button disabled before full total')
                        button.click(timeout=10000)
                    item.update(complete=True,advertised_total=listing.total,collected=len(listing.rows),skipped_malformed=listing.skipped,pages=listing.pages)
                    (out/f'{index:02d}-jobs.json').write_text(json.dumps({'source':source,'advertised_total':listing.total,'skipped_malformed':listing.skipped,'skipped':listing.skipped_rows,'jobs':listing.rows},indent=2),encoding='utf-8')
                except Exception as exc:item['error']=type(exc).__name__+': '+str(exc)[:400]
                finally:
                    page.remove_listener('response',capture)
                    item.update(seconds=round(time.monotonic()-begin,3),pages_observed=listing.pages,rows_observed=len(listing.rows))
                    try:page.screenshot(path=str(out/f'{index:02d}.png'),timeout=5000)
                    except Exception:pass
                    report['sources'].append(item)
                    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
            context.close();browser.close();browser=None
    finally:
        if browser:
            try:browser.close()
            except Exception:pass
        for proc in reversed(owned):
            try:
                if proc.is_running():
                    subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True,creationflags=0x08000000,timeout=15)
            except psutil.Error:pass
        _,alive=psutil.wait_procs(owned,timeout=5)
        guard.cleanup_after_agent(state['t0'],'workday-full-listing-verification')
        report.update(requests=requests_count[0],seconds=round(time.monotonic()-started,3),cleanup={'remaining_owned_processes':len(alive),'passed':not alive})
        report['all_listings_complete']=len(report['sources'])==19 and all(s['complete'] for s in report['sources'])
        report['has_complete_boards']=any(s.get('complete') for s in report['sources'])
        blocked_rows=[s for s in report['sources'] if not s.get('complete') and not s.get('skipped_by_plan')]
        report['blocked_sources']=[{'id':s['id'],'failure_class':s.get('failure_class'),'error':s.get('error')} for s in blocked_rows]
        (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        summary_path=os.environ.get('GITHUB_STEP_SUMMARY')
        if summary_path:
            ok_ids=[s['id'] for s in report['sources'] if s.get('complete')]
            lines=['### Official Workday Collection Summary',
                   f"- Verified complete: **{len(ok_ids)}** | Blocked/failed: **{len(blocked_rows)}**"]
            for s in blocked_rows:
                lines.append(f"- `{s['id']}` (`{s.get('failure_class') or 'error'}`): {str(s.get('error') or '')[:140]}")
            with open(summary_path,'a',encoding='utf-8') as sf:
                sf.write('\n'.join(lines)+'\n')
        print(json.dumps(report,indent=2))
    if not acceptance_ok(report,19):
        safe_session = (len(report['sources']) == len(catalog)
                        and report['cleanup']['passed'] and report['cleanup']['remaining_owned_processes'] == 0
                        and report['browser_count'] == 1 and report['production_writes'] == report['discord_sends'] == 0)
        partial = safe_session and any(r['complete'] for r in report['sources'])
        all_upstream_blocked = (safe_session and bool(blocked_rows)
                                and all(r.get('failure_class') in ('access_refused','access_challenge','service_interruption','cooldown')
                                        or 'Host challenge observed earlier' in str(r.get('error') or '')
                                        for r in blocked_rows))
        if not partial and not all_upstream_blocked:
            raise SystemExit(1)
        if partial:
            print("::warning::Incomplete Workday coverage. Only verified boards will be sealed; blocked boards listed in summary.")
        else:
            print("::warning::All requested Workday boards returned upstream 429/403/challenge; skipping publish cleanly without failing pipeline.")

if __name__=='__main__':main()
