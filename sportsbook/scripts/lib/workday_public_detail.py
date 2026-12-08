"""Read the JobPosting object a career site publishes on its canonical vacancy URL."""
import json
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
import requests

class DetailUnavailable(ValueError):
    pass

def read_page(client, url, host, timeout):
    parsed=urlsplit(url)
    if parsed.scheme!="https" or parsed.hostname!=host or "/job/" not in parsed.path:
        raise ValueError("Unexpected official job link")
    reply=client.get(url,allow_redirects=False,timeout=(min(5,timeout),min(12,timeout)),
                     headers={"User-Agent":"ABET-Jobs/1.0 (+https://abet-dashboard.vercel.app)", "Accept":"text/html"})
    if reply.status_code in (403,429) or reply.headers.get("CF-Mitigated")=="challenge":
        raise DetailUnavailable(f"Official vacancy page denied access: HTTP {reply.status_code}")
    reply.raise_for_status()
    if reply.status_code!=200 or len(reply.content)>2000000:
        return None
    soup=BeautifulSoup(reply.content,"html.parser")
    for element in soup.select('script[type="application/ld+json"]'):
        try: obj=json.loads(element.string or element.get_text())
        except ValueError: continue
        records=obj if isinstance(obj,list) else [obj]
        for rec in records:
            if not isinstance(rec,dict) or rec.get("@type")!="JobPosting":continue
            description=rec.get("description")
            if not isinstance(description,str) or len(BeautifulSoup(description,"html.parser").get_text(" ",strip=True))<80:
                continue
            return {"jobDescription":description,"startDate":rec.get("datePosted")}
    return None
