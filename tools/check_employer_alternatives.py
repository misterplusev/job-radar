"""One-time hosted review of public employer pages. Never follow discovered links."""
import concurrent.futures, json, os, re, socket, sys
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from jobradar.employer import observe, request_page, posting_id, host
from collections import defaultdict
import time

if os.getenv('GITHUB_ACTIONS') != 'true' or any(os.getenv(k) for k in os.environ if k.startswith(('SUPABASE_', 'DISCORD_'))):
    raise SystemExit('Hosted read-only job only')
inputs=json.loads(Path('tools/official_inventory_routes.json').read_text())
groups=defaultdict(list)
for u in inputs:
    assert u.startswith('https://') and not re.search('workday|teamworkonline|icims|ukg.net',host(u))
    groups[host(u)].append(u)

def load_group(part):
    out={}
    refused=False
    for url in part:
        state,links='deferred',set()
        if not refused:
            try:
                state,links=request_page(url)
                refused=state in ('http_403','http_429','challenge_or_soft_error')
            except Exception as e:
                state=type(e).__name__
            time.sleep(1.75)
        accepted=set()
        for v in links:
            p=urlsplit(v)
            if p.username or p.scheme!='https' or not p.hostname or len(v)>400:continue
            if (posting_id(v) or re.search(r'(jobs?|career|employment|open-positions|/opportunities|recruit|workday|teamworkonline|icims|ashbyhq|greenhouse|lever\.co)',p.hostname+p.path,re.I)):
                accepted.add(p.hostname+p.path)
        out[url]={'state':state,'keys':inputs[url],'links':sorted(accepted)[:150],
                  'visible_ids':sorted({posting_id(v) for v in links if posting_id(v)})[:150]}
    return out
out={}
with concurrent.futures.ThreadPoolExecutor(5) as pool:
    for results in pool.map(load_group,groups.values()):out.update(results)
try:
    dns='resolved' if socket.getaddrinfo('careers-grizzlies.icims.com',443) else 'no record'
except socket.gaierror as e:
    dns='gaierror '+str(e.errno)
print('Employer sites',len(out),'Memphis DNS',dns)
Path('audit-links.json').write_text(json.dumps(dict(pages=out,icims_dns=dns),indent=2))
