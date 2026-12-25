"""Anonymous verification. Never clicks jobs, applications, account or delivery controls."""
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import json,os,time
from playwright.sync_api import sync_playwright
if os.getenv('GITHUB_ACTIONS')!='true' or os.getenv('GITHUB_REF')!='refs/heads/master':
    raise SystemExit('Hosted production proof only')
modules=json.loads(Path('docs/job-scrapers/scrapers.json').read_text())['modules']
tables={'sportsbook':'jobs','sports_teams':'team_jobs','tech':'tech_jobs','robotics':'robotics_jobs'}
rows=[]
with sync_playwright() as driver:
    browser=driver.chromium.launch()
    for kind in ('board','dashboard_url'):
        for m in modules:
            url=m[kind]
            assert urlsplit(url).hostname in ('abet-dashboard.vercel.app','sportsbook-jobs-dashboard.vercel.app','misterplusev.github.io')
            page=browser.new_page(viewport={'width':1280,'height':850})
            row={'feed':m['id'],'surface':kind,'passed':False}
            rows.append(row)
            table=tables[m['id']]
            reads=[]
            health=[]
            attempted=[]
            def note(req):
                u=urlsplit(req.url)
                if u.path=='/jobs-health' or (u.hostname or '').endswith('.workers.dev') and 'jobs' in (u.hostname or ''):
                    attempted.append(endpoint(u))
            page.on('request',note)
            failures=[]
            def endpoint(u):
                return {'abet-jobs-scheduler.abetscrape.workers.dev':'scheduler',
                        'abet-jobs-watchdog.abetco.workers.dev':'legacy'}.get(u.hostname,'other')
            def fail(req):
                u=urlsplit(req.url)
                if u.path in ('/jobs-health','/rest/v1/'+table):
                    failures.append([endpoint(u) if u.path=='/jobs-health' else 'jobs',str(req.failure or '').split(':')[-1][:35]])
            page.on('requestfailed',fail)
            def observe(r):
                u=urlsplit(r.url)
                if u.path=='/jobs-health':
                    health.append((u.hostname,r.status))
                if u.path=='/rest/v1/'+table and r.request.method=='GET':
                    query=parse_qs(u.query)
                    if 'order' in query and 'last_seen_at' in query.get('select',[''])[0]:
                        reads.append([r.status,query.get('is_active',[None])[0]])
            page.on('response',observe)
            try:
                row['http']=page.goto(url,wait_until='domcontentloaded',timeout=30000).status
                board=page.locator('select').filter(has=page.locator('option[value="unconfirmed"]')).first
                board.wait_for(state='visible',timeout=25000)
                page.locator('.job-card').first.wait_for(state='visible',timeout=55000)
                row['active_rows_visible']=page.locator('.job-card').count()
                row['active_only']=bool(reads) and all(c in (200,206) and scope=='eq.true' for c,scope in reads)
                assert row['active_only']
                if m['id']=='sports_teams':
                    board.select_option('unconfirmed')
                    page.wait_for_function('''() => [...document.querySelectorAll('.job-badge')].some(b=>b.textContent==='Unconfirmed')''',timeout=35000)
                    row['unconfirmed_visible']=True
                    board.select_option('active')
                    page.wait_for_function('''() => [...document.querySelectorAll('.job-badge')].some(b=>b.textContent==='Active')''',timeout=35000)
                if m['id']=='robotics' and kind=='dashboard_url':
                    row['saw_preview']='Preview' in page.locator('.board-results').first.inner_text()
                    page.wait_for_function('''() => [...document.querySelectorAll('.board-results')].some(b=>b.innerText.includes('Showing'))''',timeout=185000)
                    row['cursor_finished']=len(reads)>3 and all(c in (200,206) and scope=='eq.true' for c,scope in reads)
                    assert row['cursor_finished'] and not page.locator('.board-error').count()
                if m['id']=='sports_teams' and kind=='board':
                    row['export_control']=page.locator('#export-marks').count()==1
                    assert row['export_control']
                if m['id']=='sportsbook' and kind=='dashboard_url':
                    row['scheduler_status_loaded']=('abet-jobs-scheduler.abetscrape.workers.dev',200) in health
                    assert row['scheduler_status_loaded']
                row['passed']=True
            except Exception as exc:
                row.update(error=type(exc).__name__,controls=page.locator('select').count(),read_count=len(reads),cards=page.locator('.job-card').count())
            finally:
                row.update(attempted_status=attempted[:3],health_requests=[[endpoint(urlsplit('https://'+host)),status] for host,status in health],
                           read_status=[c for c,_ in reads],network_failed=failures[:6])
                print(json.dumps(row),flush=True)
                page.close()
                Path('live-boards.json').write_text(json.dumps(rows,indent=2))
    browser.close()
if len(rows)!=8 or not all(r['passed'] for r in rows):raise SystemExit('Incomplete production UI proof')
