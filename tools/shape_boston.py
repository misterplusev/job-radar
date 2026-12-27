"""Measure the published corporate page shape only. No Workday or writes to external services."""
import json, os, requests, re, time
from bs4 import BeautifulSoup
assert os.getenv("GITHUB_ACTIONS")=="true" and not any(k.startswith(("SUPABASE_", "DISCORD_")) for k in os.environ)
with requests.Session() as s:
    out={}
    for a in ('filteringPagination','filteringCareers','careers'):
        if a=='careers':
            resp=s.get('https://bostondynamics.com/careers/',timeout=12,allow_redirects=False)
        else:
            resp=s.post('https://bostondynamics.com/wp-admin/admin-ajax.php',timeout=12,allow_redirects=False,
                    data=dict(action=a,searchTerm="",location="",timeType="",jobType="",jobFamily="",paged=1))
        soup=BeautifulSoup(resp.text,'html.parser')
        txt=" ".join(soup.stripped_strings)
        ch=bool(re.search('captcha|attention required|access denied|just a moment|cf-challenge|cf-chl-|challenge-platform|verify you are human|request blocked',resp.text,re.I))
        out[a]=dict(code=resp.status_code,size=len(resp.content),challenge=ch,
            elements=len(soup.find_all("li")),cards=len(soup.select('a.Careers-title')),wd_links=len(soup.select('a[href*="myworkdayjobs.com"]')),
            pager=[t.get_text(strip=True)[:60] for t in soup.select(".Careers-pagination__mobile")],
            pages=re.findall(r'Page\s*\d+\s*(?:/|of)\s*\d+',txt,re.I)[:4],
            classes=sorted({k for tag in soup.select('[class]') for k in tag.get("class",[]) if re.fullmatch(r'[\w\-]{1,50}',k) and re.search("career|pagin",k,re.I)})[:35],
            page_digits=[int(t) for t in re.findall(r'\b\d{1,3}\b',txt)[:20]] if a=='filteringPagination' else [])
        if resp.status_code!=200 or ch:break
        time.sleep(2)
    print(json.dumps(out))
    with open("audit-links.json","w") as f: json.dump(out,f)
