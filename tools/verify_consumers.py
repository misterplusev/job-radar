"""Read-only deployed consumer checks for the jobs database key cutover."""
import concurrent.futures, json, re, time, urllib.request, urllib.parse, urllib.error
from pathlib import Path
import os

def get(url,headers=None):
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers or {}),timeout=30) as r:
        assert r.status in (200,206)
        return r.read(12_000_000).decode('utf-8','replace')
def read_public(url):
    html=get(url+'?jobs_verify='+str(int(time.time())))
    refs=re.findall(r'''(?:src|href)=["']([^"']+\.js(?:\?[^"']*)?)["']''',html)
    # Analytics is not a database client. Only app assets participate in this gate.
    refs=[p for p in refs if not p.startswith('/_vercel/insights/')]
    def asset(p):
        full=urllib.parse.urljoin(url,p)
        if urllib.parse.urlsplit(full).netloc!=urllib.parse.urlsplit(url).netloc:return ''
        try: return get(full)
        except urllib.error.HTTPError as exc:
            print('Required asset failed',urllib.parse.urlsplit(full).path,exc.code)
            raise
    pages=[html]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for text in pool.map(asset,sorted(set(refs))[:60]):
            pages.append(text)
    text='\n'.join(pages)
    found=pub in text
    return {'public_key_present':found,'documents_read':len(pages),'all_locations_control':('international checked' in text or 'international" checked' in text) if 'github.io' in url else None}
pub=re.search(r'SB_ANON="(sb_publishable_[\w-]+)"',Path('sports_teams/board/live.html').read_text()).group(1)
sites=['https://misterplusev.github.io/'+p+'/' for p in ['job-radar','jobradar-tech-board','robotics-jobradar-board']]+['https://sportsbook-jobs-dashboard.vercel.app/','https://abet-dashboard.vercel.app/']
results={}
for u in sites:
    try:results[u]=read_public(u)
    except Exception as exc:results[u]={'error':type(exc).__name__,'status':getattr(exc,'code',None)}
root='https://alxgteasytezekyunyjk.supabase.co/rest/v1/'
for table in ['jobs','team_jobs','tech_jobs','robotics_jobs']:
    rows=json.loads(get(root+table+'?select=id&is_active=eq.true&limit=1',{'apikey':pub}))
    results[table]={'active_read':len(rows)==1}
for table in ['applications','team_applications','tech_applications','robotics_applications','job_application_marks','jobs_with_applied','team_jobs_with_applied','robotics_jobs_with_applied','tech_jobs_with_applied']:
    try:
        get(root+table+'?select=*&limit=0',{'apikey':pub})
        results[table]={'denied':False}
    except urllib.error.HTTPError as e:
        results[table]={'denied':e.code in (401,403,404),'http':e.code}
Path('consumer-check.json').write_text(json.dumps(results,indent=2))
print(json.dumps(results,indent=2))
assert all('error' not in row and not any(v is False for v in row.values()) for row in results.values())
