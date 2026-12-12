"""Read only the specific job on a known employer portal. No generic page-text fallback."""
import re
from urllib.parse import parse_qs, quote, urlsplit

from bs4 import BeautifulSoup
from providers import adp
from publish_teams import _clean_text
from teamwork_detail import words

HOSTS = {
    'aeg_kings':'aegworldwide.com',
    'adp': 'workforcenow.adp.com', 'bamboohr': '.bamboohr.com', 'bkse': 'bkse.com',
    'icims': '.icims.com', 'jazzhr': '.applytojob.com', 'jobvite': 'jobs.jobvite.com',
    'paycor': 'recruitingbypaycor.com', 'paylocity': 'recruiting.paylocity.com',
    'successfactors': '.successfactors.com', 'applicantpro': '.isolvedhire.com',
}
REGIONS = {
    'paycor': '#gnewtonJobDescriptionText', 'icims': '.iCIMS_InfoMsg_Job .iCIMS_Expandable_Text',
    'jobvite': '.jv-job-detail-description', 'jazzhr': '#job_description, .job_description',
    'successfactors': '.externalPosting', 'paylocity': '#job-description',
}
HTML = {'User-Agent': 'ABET-TeamsJobs/1.0 (+https://misterplusev.github.io/job-radar/)',
        'Accept': 'text/html,application/xhtml+xml'}
CACHE = {}


def require(test):
    if not test:
        raise ValueError('Employer job identity or detail mismatch')


def fetch(client, row, structured):
    platform, url = row['platform'], row['url']
    host = HOSTS[platform]
    p = urlsplit(url)
    if platform == 'applicantpro' and p.netloc == 'stlcardinals.aaimtrack.com':
        host = p.netloc
    require(p.scheme == 'https' and p.hostname == p.netloc and
            (p.netloc.endswith(host) if host.startswith('.') else p.netloc == host))
    title = words(row['title'])
    require(title)

    def get(target, **options):
        response = client.get(target, timeout=12, allow_redirects=False, **options)
        response.raise_for_status()
        require(response.status_code == 200)
        return response

    if platform == 'adp':
        q = parse_qs(p.query)
        cid, ccid, rid = (q[k][0] for k in ('cid', 'ccId', 'jobId'))
        require(all(re.fullmatch(r'[\w-]+', v) for v in (cid, ccid, rid)))
        key = (platform, cid, ccid)
        if key not in CACHE:
            index = {}
            adp.scrape('', '', cid, session=client, ccid=ccid, timeout=12, item_ids=index)
            CACHE[key] = index
        item = CACHE[key][rid]
        obj = get(adp.BASE + '/' + quote(item, safe=''), headers=adp.UA,
                  params={'cid':cid, 'ccId':ccid, 'lang':'en_US'}).json()
        require(str(obj.get('itemID')) == item and
                str(obj.get('requisitionId') or obj.get('clientRequisitionID')) == rid and
                words(obj.get('requisitionTitle')) == title)
        return obj['requisitionDescription']
    if platform == 'bamboohr':
        require(re.fullmatch(r'/careers/\d+/?', p.path))
        target = 'https://' + p.netloc + p.path.rstrip('/')
        obj = get(target + '/detail').json()['result']['jobOpening']
        require(words(obj['jobOpeningName']) == title)
        if obj.get('jobOpeningShareUrl'):
            share = urlsplit(obj['jobOpeningShareUrl'])
            require(share.netloc == p.netloc and share.path.rstrip('/') == p.path.rstrip('/'))
        return obj['description']
    if platform == 'bkse':
        jid = p.path.rstrip('/').split('/')[-1]
        require(jid.isdigit() and set(parse_qs(p.query)['gh_jid']) == {jid})
        if platform not in CACHE:
            jobs = get('https://boards-api.greenhouse.io/v1/boards/bseglobal/jobs?content=true').json()['jobs']
            index = {str(j['id']):j for j in jobs}
            require(len(index) == len(jobs))
            CACHE[platform] = index
        job = CACHE[platform][jid]
        require(words(job['title']) == title)
        return job['content']
    if platform == 'aeg_kings':
        require(re.fullmatch(r'/careers/jobs/KINGS[0-9]+/[^/]+/?', p.path))
    response = get(url, headers=HTML, params={'in_iframe':'1'} if platform == 'icims' else None)
    item = structured(response.text)
    if item and item.get('title'):
        if platform == 'aeg_kings':
            require(words(BeautifulSoup(response.text,'html.parser').find('h1').get_text(' ',strip=True)) == title)
        require(words(item['title']) == title)
        if len(_clean_text(item.get('description'))) >= 80:
            return item['description']
    soup = BeautifulSoup(response.text, 'html.parser')
    require(title in words(soup.get_text(' ', strip=True)))
    selector = REGIONS.get(platform)
    regions = soup.select(selector) if selector else []
    require(len(regions) == 1 or platform == 'icims' and regions)
    return ' '.join(element.get_text(' ', strip=True) for element in regions)
