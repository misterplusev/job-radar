import test from 'node:test';
import assert from 'node:assert/strict';
import worker, { MODULES, JobsScheduler, dueSlot, nextWake } from './worker.mjs';

function fixture(initial = { paused: false, modules: {} }) {
  let stored = structuredClone(initial);
  const state = { storage: { get: async () => structuredClone(stored), put: async (_, value) => { stored = structuredClone(value); }, getAlarm: async () => null, setAlarm: async () => {}, deleteAlarm: async () => {} },
    blockConcurrencyWhile: callback => callback() };
  return { instance: new JobsScheduler(state, { GITHUB_TOKEN: 'fake' }), value: () => stored };
}
const NOW = Date.parse('2026-11-11T06:40:00Z');
test('hourly slots roll back before the scheduled minute', () => {
  assert.equal(dueSlot(Date.parse('2026-11-11T06:08:00Z'), 9), '2026-11-11T05:09:00.000Z');
  assert.equal(dueSlot(NOW, 37), '2026-11-11T06:37:00.000Z');
});
test('slots honour the per-module cadence and stagger', () => {
  // every 4h: robotics hours 0,4,8...; tech 1,5,9...; sports_teams 2,6,10...; sportsbook 3,7,11...
  assert.equal(dueSlot(NOW, 9, 4, 0), '2026-11-11T04:09:00.000Z');
  assert.equal(dueSlot(NOW, 37, 4, 1), '2026-11-11T05:37:00.000Z');
  assert.equal(dueSlot(NOW, 23, 4, 2), '2026-11-11T06:23:00.000Z');
  assert.equal(dueSlot(NOW, 0, 4, 3), '2026-11-11T03:00:00.000Z');
  assert.equal(dueSlot(Date.parse('2026-11-11T00:05:00Z'), 9, 4, 0), '2026-11-10T20:09:00.000Z');
  assert.deepEqual(MODULES.map(m => m.id), ['robotics', 'tech', 'sports_teams', 'sportsbook']);
  // One scheduler, one cadence, and no two modules share an hour.
  assert.deepEqual(MODULES.map(m => m.everyHours), [12, 12, 12, 12]);
  assert.deepEqual(MODULES.map(m => m.hourOffset).sort((a,b) => a-b), [0, 9, 10, 11]);
  const used = new Set();
  for (const m of MODULES) for (let h = m.hourOffset; h < 24; h += m.everyHours) { assert.ok(!used.has(h)); used.add(h); }
  assert.equal(used.size, 8);
  for (const m of MODULES) assert.equal(24 % m.everyHours, 0);
});
test('alarm wake includes exact module slots and bounded recovery checks', () => {
  assert.equal(nextWake(Date.parse('2026-11-11T12:08:00Z')), Date.parse('2026-11-11T12:09:00Z'));
  assert.equal(nextWake(Date.parse('2026-11-11T09:36:00Z')), Date.parse('2026-11-11T09:37:00Z'));
  assert.equal(nextWake(Date.parse('2026-11-11T10:22:00Z')), Date.parse('2026-11-11T10:23:00Z'));
  assert.equal(nextWake(Date.parse('2026-11-11T10:58:00Z')), Date.parse('2026-11-11T11:00:00Z'));
  assert.equal(nextWake(Date.parse('2026-11-11T06:36:00Z')), Date.parse('2026-11-11T06:40:00Z'));
  assert.equal(nextWake(NOW), NOW + 300000);
});
test('repeated ticks dispatch once and preserve accepted receipts', async () => {
  const { instance, value } = fixture(); const calls = [];
  instance.github = async (path, body) => { if (body) { calls.push(body); return null; } return { workflow_runs: [] }; };
  await instance.tick('cron', NOW); await instance.tick('cron', NOW + 300000);
  assert.equal(calls.length, 4); assert.equal(value().modules.tech.attempts, 1);
  assert.equal(value().modules.robotics.dispatch_origin, 'cron');
  assert.equal(value().modules.sportsbook.attempts, 1);
});
test('run title recovery prevents redispatch after lost local acknowledgement', async () => {
  const { instance } = fixture();
  instance.github = async (path, body) => {
    assert.equal(body, undefined);
    const config = MODULES.find(m => path.includes(`repos/${m.repo}/actions/workflows/${m.workflow}/`));
    assert.ok(config);
    return { workflow_runs: [{ id: 1, display_title: `${config.prefix} ${dueSlot(NOW, config.minute, config.everyHours, config.hourOffset)}`, status: 'completed', conclusion: 'success', updated_at: new Date(NOW).toISOString() }] };
  };
  const result = await instance.tick('cron', NOW);
  assert.equal(result.modules.tech.status, 'success');
});
test('an existing running workflow defers dispatch', async () => {
  const { instance } = fixture();
  instance.github = async (path, body) => { assert.equal(body, undefined); return { workflow_runs: [{ status: 'in_progress' }] }; };
  assert.equal((await instance.tick('cron', NOW)).modules.tech.status, 'deferred_running');
});
test('pause performs no GitHub operations', async () => {
  const { instance } = fixture({ paused: true, modules: {} });
  instance.github = async () => { throw new Error('must not call'); };
  assert.equal((await instance.tick('cron', NOW)).paused, true);
});
test('dispatch attempts are bounded and stale health is exposed', async () => {
  const { instance } = fixture(); let calls = 0;
  instance.github = async (path, body) => { if (body) calls++; return body ? null : { workflow_runs: [] }; };
  await instance.tick('cron', NOW); await instance.tick('cron', NOW + 16 * 60000);
  const result = await instance.tick('cron', NOW + 17 * 60000);
  assert.equal(calls, 8);
  assert.equal(instance.health(result, NOW + 3600000).status, 'degraded');
});
test('health allows one full period plus grace before calling a module overdue', () => {
  const { instance } = fixture();
  const modules = Object.fromEntries(MODULES.map(m => [m.id, { last_success: new Date(NOW).toISOString(), error: null }]));
  const state = { paused: false, last_scheduler_tick: new Date(NOW + 12 * 3600000).toISOString(), modules };
  assert.equal(instance.health(state, NOW + 12 * 3600000 + 60000).status, 'healthy');
  state.last_scheduler_tick = new Date(NOW + 13 * 3600000).toISOString();
  assert.equal(instance.health(state, NOW + 13 * 3600000).status, 'degraded');
});
test('sports teams dispatches its own workflow without blocking robotics', async () => {
  const { instance } = fixture(); const writes=[];
  instance.github = async(path, body) => {
    if(body){writes.push({path,body});return null;}
    return { workflow_runs: path.includes('sports-teams.yml') ? [{status:'in_progress'}] : [] };
  };
  const result=await instance.tick('alarm',NOW);
  assert.equal(result.modules.sports_teams.status,'deferred_running');
  assert.equal(writes.length,3);
  assert.ok(writes.some(w=>w.path.includes('sportsbook-scrape.yml')));
  assert.equal(writes.filter(w=>w.path.includes('pipeline.yml')).length,2);
});
test('public mutating endpoints require a control token', async () => {
  const response = await worker.fetch(new Request('https://example/enable', { method: 'POST' }), { CONTROL_TOKEN: 'fake' });
  assert.equal(response.status, 401);
});

// ---- sportsbook: GitHub Actions workflow_dispatch (same scheduler contract as robotics/tech/sports_teams) ----
const SB = MODULES.find(m => m.id === 'sportsbook');
const SB_SLOT = dueSlot(NOW, SB.minute, SB.everyHours, SB.hourOffset);
const SB_SPACE_ROLLBACK = { id: 'sportsbook', kind: 'space', urlEnv: 'SPORTSBOOK_SPACE_URL', minute: 0, everyHours: 12, hourOffset: 11 };
function sbGithubFixture(runsFn) {
  const made = fixture(); const calls = [];
  made.instance.github = async (path, body) => {
    if (path.includes('sportsbook-scrape.yml')) {
      calls.push({ path, body });
      return body ? null : { workflow_runs: runsFn() };
    }
    return body ? null : { workflow_runs: [{ status: 'in_progress' }] };
  };
  return { ...made, calls };
}
test('sportsbook is dispatched via workflow_dispatch once per slot, with the slot as its receipt', async () => {
  const { instance, calls, value } = sbGithubFixture(() => []);
  await instance.tick('alarm', NOW); await instance.tick('alarm', NOW + 300000);
  const runs = calls.filter(c => c.body);
  assert.equal(runs.length, 1);
  assert.equal(runs[0].path, 'repos/misterplusev/job-radar/actions/workflows/sportsbook-scrape.yml/dispatches');
  assert.deepEqual(runs[0].body, { ref: 'master', inputs: { scheduler_slot: SB_SLOT, trigger_source: 'cloudflare' } });
  assert.equal(value().modules.sportsbook.attempts, 1);
  assert.equal(value().modules.sportsbook.status, 'awaiting_run');
});
test('sportsbook slot is complete when GitHub reports that slot finished', async () => {
  const ended = new Date(NOW - 60000).toISOString();
  const { instance, calls } = sbGithubFixture(() => [{ id: 88, display_title: `${SB.prefix} ${SB_SLOT}`, status: 'completed', conclusion: 'success', updated_at: ended, html_url: 'https://example/88' }]);
  const result = await instance.tick('alarm', NOW);
  assert.equal(result.modules.sportsbook.status, 'success');
  assert.equal(result.modules.sportsbook.last_success, ended);
  assert.equal(calls.filter(c => c.body).length, 0);
});
test('a sportsbook run that ended failure is reported, not retried', async () => {
  const { instance, calls } = sbGithubFixture(() => [{ id: 89, display_title: `${SB.prefix} ${SB_SLOT}`, status: 'completed', conclusion: 'failure', updated_at: new Date(NOW).toISOString(), html_url: 'https://example/89' }]);
  const result = await instance.tick('alarm', NOW);
  assert.equal(result.modules.sportsbook.status, 'failure');
  assert.match(result.modules.sportsbook.error, /Run 89 completed failure/);
  assert.equal(calls.filter(c => c.body).length, 0);
});
test('a running sportsbook scrape defers the request and keeps the last success', async () => {
  const made = fixture({ paused: false, modules: { sportsbook: { slot: 'older', attempts: 1, last_success: '2026-11-11T03:16:00.000Z' } } });
  let dispatches = 0;
  made.instance.github = async (path, body) => {
    if (body) dispatches++;
    return path.includes('sportsbook-scrape.yml')
      ? { workflow_runs: [{ id: 90, display_title: 'sportsbook-scrape manual', status: 'in_progress' }, { id: 80, status: 'completed', conclusion: 'success', updated_at: '2026-11-11T03:16:00.000Z' }] }
      : { workflow_runs: [{ status: 'in_progress' }] };
  };
  const result = await made.instance.tick('alarm', NOW);
  assert.equal(result.modules.sportsbook.status, 'deferred_running');
  assert.equal(result.modules.sportsbook.last_success, '2026-11-11T03:16:00.000Z');
  assert.equal(dispatches, 0);
});
test('sportsbook requests are bounded at two per slot', async () => {
  const { instance, calls } = sbGithubFixture(() => []);
  const start = Date.parse('2026-11-11T11:00:00Z');
  await instance.tick('alarm', start); await instance.tick('alarm', start + 16 * 60000);
  const result = await instance.tick('alarm', start + 32 * 60000);
  assert.equal(calls.filter(c => c.body).length, 2);
  assert.equal(result.modules.sportsbook.status, 'failed');
});
test('a failing sportsbook workflow lookup does not block the other three', async () => {
  const { instance } = fixture(); const writes = [];
  instance.github = async (path, body) => {
    if (path.includes('sportsbook-scrape.yml')) throw new Error('GitHub 502 sportsbook-scrape.yml');
    if (body) { writes.push(path); return null; }
    return { workflow_runs: [] };
  };
  const result = await instance.tick('alarm', NOW);
  assert.equal(writes.length, 3);
  assert.equal(result.modules.sportsbook.status, 'error');
  assert.match(result.modules.sportsbook.error, /GitHub 502/);
});
test('Space requests carry the read token and run token, and never put them in errors (rollback path)', async () => {
  const { instance } = fixture();
  instance.env = { SPORTSBOOK_SPACE_URL: 'https://space.example/', SPACE_READ_TOKEN: 'read-secret', SPACE_RUN_TOKEN: 'run-secret' };
  const seen = []; const original = globalThis.fetch;
  globalThis.fetch = async (url, init) => { seen.push({ url, init }); return new Response('{}', { status: seen.length === 1 ? 200 : 500 }); };
  try {
    await instance.space(SB_SPACE_ROLLBACK, '/api/run?slot=x', true);
    await assert.rejects(() => instance.space(SB_SPACE_ROLLBACK, '/api/health'), error => !/secret/.test(error.message) && /Space 500 \/api\/health/.test(error.message));
  } finally { globalThis.fetch = original; }
  assert.equal(seen[0].url, 'https://space.example/api/run?slot=x');
  assert.equal(seen[0].init.method, 'POST');
  assert.equal(seen[0].init.headers.Authorization, 'Bearer read-secret');
  assert.equal(seen[0].init.headers['X-Run-Token'], 'run-secret');
  assert.equal(seen[1].init.headers['X-Run-Token'], undefined);
});

test('slower schedule preserves all four last slots during the cutover', () => {
 const at=Date.parse('2026-11-17T00:40:00Z');
 assert.deepEqual(MODULES.map(m => dueSlot(at,m.minute,m.everyHours,m.hourOffset)),
 ['2026-11-17T00:09:00.000Z','2026-11-16T21:37:00.000Z','2026-11-16T22:23:00.000Z','2026-11-16T23:00:00.000Z']);
});
for (const status of ['success','degraded','failed']) {
 test('Space rebuild does not replay a completed '+status+' slot (rollback path)', async () => {
  const slot=dueSlot(NOW,SB.minute,SB.everyHours,SB.hourOffset);
  const made=fixture();
  const state={paused:false,last_tick:new Date(NOW).toISOString(),modules:{sportsbook:{slot,status,attempts:1,last_success:new Date(NOW-60000).toISOString()}}};
  let sends=0;
  made.instance.space=async(config,path,run=false)=>{if(run)sends++;return {scrape_running:false,scheduler_slot:null};};
  await made.instance.tickSpace(SB_SPACE_ROLLBACK,state.modules.sportsbook,state.modules.sportsbook,state,slot,'alarm',NOW);
  assert.equal(sends,0); assert.equal(state.modules.sportsbook.status,status);
  if(status!=='success')assert.match(state.modules.sportsbook.error,/ended/);
 });
}

test('a later full recovery verifies a failed slot without erasing its first receipt', async () => {
  const slot = dueSlot(NOW, 9, 12, 0);
  const failed = { id: 41, workflow_id: 123, head_branch: 'master', event: 'workflow_dispatch',
    display_title: 'job-radar ' + slot, status: 'completed', conclusion: 'failure', html_url: 'https://example/41',
    run_started_at: '2026-11-11T00:10:00Z', updated_at: '2026-11-11T00:13:00Z' };
  const fixed = { ...failed, id: 42, display_title: failed.display_title + ' recovery',
    run_started_at: '2026-11-11T03:44:00Z', updated_at: '2026-11-11T03:47:00Z', conclusion: 'success', html_url: 'https://example/42' };
  const cases = [
    { newer: [fixed], recovered: true },
    { newer: [{ ...fixed, display_title: 'job-radar manual-recovery' }] },
    { newer: [{ ...fixed, display_title: 'job-radar 2026-11-10T12:09:00.000Z recovery' }] },
    { newer: [{ ...fixed, run_started_at: failed.run_started_at }] },
    { newer: [{ ...fixed, head_branch: 'dev' }] },
    { newer: [{ ...fixed, workflow_id: 456 }] },
    { newer: [{ ...fixed, event: 'pull_request' }] },
    { newer: [fixed, { ...fixed, id: 43, run_started_at: '2026-11-11T04:01:00Z', conclusion: 'failure' }] },
    { newer: [fixed, { ...fixed, id: 44, run_started_at: null, created_at: '2026-11-11T04:01:00Z', status: 'queued', conclusion: null }] },
    { newer: [fixed, { ...fixed, id: 45, run_started_at: '2026-11-11T04:01:00Z', status: 'in_progress', conclusion: null }] },
  ];
  for (const { newer, recovered } of cases) {
    const { instance } = fixture();
    instance.github = async (path, body) => body ? null : { workflow_runs:
      path.includes('misterplusev/job-radar/actions/workflows/pipeline.yml') ? [...newer, failed] : [] };
    const state = await instance.tick('manual', NOW);
    const record = state.modules.robotics;
    assert.equal(record.status, recovered ? 'success' : 'failure');
    assert.equal(record.slot_status, 'failure');
    assert.equal(record.run_id, failed.id);
    assert.equal(record.run_url, failed.html_url);
    if (recovered) {
      assert.deepEqual(record.recovery, { run_id: fixed.id, run_url: fixed.html_url, completed_at: fixed.updated_at });
      assert.equal(record.error, null);
      assert.ok(!instance.health(state, NOW).overdue.some(item => item.startsWith('robotics')));
    } else {
      assert.equal(record.recovery, undefined);
      assert.match(record.error, /Run 41 completed failure/);
    }
  }
});

test('next slot retains the verified prior recovery and can reconstruct it after a restart', async () => {
  const now = Date.parse('2026-12-25T12:10:00Z');
  const failed = {id: 10, workflow_id: 123, head_branch:'master', event:'workflow_dispatch',
    display_title:'job-radar 2026-12-25T00:09:00.000Z', status:'completed', conclusion:'failure',
    updated_at:'2026-12-25T00:15:00Z'};
  const recovered = {...failed,id:11,display_title:failed.display_title+' recovery',conclusion:'success',
    run_started_at:'2026-12-25T08:29:00Z',updated_at:'2026-12-25T08:32:59Z'};
  const older = {...failed,id:9,display_title:'job-radar 2026-12-24T12:09:00.000Z',conclusion:'success',
    updated_at:'2026-12-24T12:14:19Z'};
  const current = {...failed,id:12,display_title:'job-radar 2026-12-25T12:09:00.000Z',status:'in_progress',
    conclusion:null,updated_at:'2026-12-25T12:09:30Z'};
  for (const [prior, history, expected] of [
    [{last_success:recovered.updated_at}, [],recovered.updated_at],
    [{},[recovered,failed],recovered.updated_at],
    [{},[{...recovered,head_branch:'other'},failed],older.updated_at],
    [{},[recovered],older.updated_at],
    [{},[{...recovered,updated_at:'2026-12-28T00:00:00Z'},failed],older.updated_at],
  ]) {
    const {instance}=fixture({paused:false,modules:{robotics:prior}});
    instance.github = async (path,body) => body ? null : {workflow_runs:
      path.includes('misterplusev/job-radar/actions/workflows/pipeline.yml') ? [current, ...history,older] : []};
    const state=await instance.tick('manual',now);
    assert.equal(state.modules.robotics.last_success,expected);
    assert.equal(state.modules.robotics.status,'in_progress');
    assert.equal(state.modules.robotics.run_id,current.id);
    assert.equal(instance.health(state,now).overdue.includes('robotics successful execution'),expected===older.updated_at);
  }
});
