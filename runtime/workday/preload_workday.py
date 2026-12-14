"""Select fresh boards across up to three digest-verified releases with this hosted runner's read-only GitHub token."""
from datetime import datetime,timezone
import gzip
import hashlib
import json,os,re,sys
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from jobradar.workday_snapshot import RELEASE_URL, _unpack
from runtime.workday.employer_bridge import checked_at, augment

def compose(assets, download, now, catalog):
    """Keep a board intact. Never union jobs within a board or move its timestamp."""
    known = {"/".join(r[k] for k in ("host", "tenant", "site")): r["id"] for r in catalog}
    order = lambda a: tuple(map(int, re.findall(r"\d+", a["name"])))
    selected, latest = {}, None
    for asset in sorted(assets, key=order, reverse=True)[:3]:
        timestamp = order(asset)[0]
        if now.timestamp() - timestamp > 10801:
            break
        try:
            raw = download(asset)
            if len(raw) != asset["size"] or asset.get("digest") != "sha256:" + hashlib.sha256(raw).hexdigest():
                raise ValueError("unverified release")
            bundle = _unpack(raw)
            at = datetime.fromisoformat(bundle["observed_at"])
            if not at.tzinfo or int(at.timestamp()) != timestamp or not -60 <= (now-at).total_seconds() <= 10800:
                raise ValueError("expired or mismatched release timestamp")
            boards = bundle["boards"]
            if (bundle["schema"] != 1 or not isinstance(boards,dict) or not boards or set(boards)-set(known)
                or set(bundle.get("missing_sources", [])) != {known[k] for k in known.keys()-boards.keys()}
                or not all(isinstance(v,dict) for v in boards.values())):
                raise ValueError("invalid coverage")
        except (KeyError, AttributeError, TypeError, ValueError, EOFError, OSError, requests.RequestException) as exc:
            print(f"::warning::Workday asset {asset['id']} ignored ({type(exc).__name__})")
            continue
        if latest is None:
            latest = at
        added = 0
        for key, board in boards.items():
            if key not in selected:
                # A composed release can include an older board. Never move its observation clock.
                try:
                    observed = checked_at(board.get("observed_at",at.isoformat()),now)
                    if observed > at:
                        continue
                except (ValueError, TypeError):
                    continue
                selected[key] = dict(board, observed_at=observed.isoformat())
                added += 1
        print(f"Verified Workday asset {asset['id']}, added {added} boards observed {at.isoformat()}")
        if len(selected) == len(known):
            break
    if not selected:
        return None
    missing = sorted(known[k] for k in known.keys()-selected.keys())
    return dict(schema=1, observed_at=latest.isoformat(), boards=selected, missing_sources=missing)


def main():
    assert os.environ.get("GITHUB_ACTIONS")=="true"
    token=os.environ["GH_TOKEN"]
    headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json"}
    reply=requests.get(RELEASE_URL,headers=headers,timeout=(5,15))
    reply.raise_for_status()
    assets=[a for a in reply.json()["assets"] if a.get("state")=="uploaded" and
            re.fullmatch(r"listings-[0-9]+-[0-9]+\.json\.gz",a["name"]) and 0<a["size"]<=3000000]
    def download(asset):
        endpoint=f'https://api.github.com/repos/misterplusev/job-radar/releases/assets/{int(asset["id"])}'
        data=requests.get(endpoint,headers={**headers,"Accept":"application/octet-stream"},timeout=(5,30))
        data.raise_for_status()
        return data.content
    catalog=json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf-8"))
    if len(catalog) != 19: raise ValueError("unexpected catalog size")
    now=datetime.now(timezone.utc)
    bundle=compose(assets, download, now, catalog)
    # Optional operator-reviewed SHA pin. GitHub API only, fixed repo, no new credentials.
    pin=os.environ.get("WORKDAY_EMPLOYER_SHA256","")
    if re.fullmatch(r"[0-9a-f]{64}",pin):
        try:
            candidate,=[a for a in reply.json()["assets"] if a.get("state")=="uploaded"
                        and a["name"]=="authorised-boards.json.gz"
                        and a["size"]<=3000000 and a.get("digest")=="sha256:"+pin]
            body=download(candidate)
            if len(body)!=candidate["size"] or hashlib.sha256(body).hexdigest()!=pin:
                raise ValueError("employer digest mismatch")
            exports=_unpack(body)
            if not isinstance(exports,dict):
                raise ValueError("invalid exports")
            bundle, report=augment(bundle,exports,catalog,now)
            print("Employer recovery counts", {s:list(report.values()).count(s) for s in sorted(set(report.values()))})
        except (KeyError, ValueError, TypeError, requests.RequestException, OSError, EOFError):
            print("::warning::Employer inventory rejected. Preserving ordinary collection.")
    if bundle is None:
        print("No fresh verified boards. Direct collection will run.")
        if os.environ.get("REQUIRE_FRESH_WORKDAY")=="1": raise ValueError("expected fresh snapshot")
        return
    missing=bundle["missing_sources"]
    if missing:
        print(f"::warning::Incomplete coverage. Missing Workday boards: {missing}")
    raw=gzip.compress(json.dumps(bundle, separators=(",",":")).encode())
    _unpack(raw)
    path=Path(os.environ["RUNNER_TEMP"])/"verified-workday-catalog.json.gz"
    tmp=path.with_suffix(".tmp");tmp.write_bytes(raw);tmp.replace(path)
    with open(os.environ["GITHUB_ENV"],"a",encoding="utf-8") as out:print("WORKDAY_LISTINGS_FILE="+str(path),file=out)
    print(f'Workday coverage {len(bundle["boards"])}/{len(catalog)}')
if __name__=="__main__":main()
