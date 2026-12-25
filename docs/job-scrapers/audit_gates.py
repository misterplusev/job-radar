"""Separate infrastructure defects from provider gaps. Both gates remain mandatory."""
import json,sys
from pathlib import Path

def assess(health,queues):
    groups={'infrastructure':{},'coverage':{}}
    expected={'sports_teams','robotics','tech','sportsbook'}
    modules=health['modules']
    if len(modules)!=4 or {m['id'] for m in modules}!=expected or set(queues)!=expected:
        raise ValueError('missing or duplicate feeds')
    for m in modules:
        feed=m['id']
        queue=queues[feed]
        infra=list(queue['warnings'])
        coverage=[]
        for warning in m['warnings']+queue['source_window']['warnings']:
            if warning in ('unverified_sources','check_empty_employer_board_for_move','live_health_degraded'):
                coverage.append(warning)
            else:
                infra.append(warning)
        if queue.get('coverage',{}).get('unconfirmed_24h',0)>0:
            coverage.append('unconfirmed_24h')
        if queue.get('retention',{}).get('closed_unseen_24h',0):
            infra.append('retention_closed_unseen')
        groups['infrastructure'][feed]=infra
        groups['coverage'][feed]=coverage
    return groups

if __name__=='__main__':
    scope=sys.argv[1]
    def read(file):return json.loads(Path(file).read_text(encoding='utf8'))
    result=assess(read('jobs-verification.json'),read('jobs-queue-health.json'))[scope]
    Path('gate-'+scope+'.json').write_text(json.dumps(result,indent=2))
    for feed,issues in result.items():
        if issues:print('::error::'+scope+' / '+feed+' / '+', '.join(issues))
    raise SystemExit(int(any(result.values())))
