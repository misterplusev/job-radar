// Sportsbook Discord delivery is a GitHub workflow started by the scheduler after each sportsbook slot.
// Run: node --test runtime/cloudflare/test_scheduler.mjs runtime/cloudflare/test_guardrails.mjs runtime/cloudflare/test_delivery.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { MODULES, JobsScheduler, dueSlot } from './worker.mjs';

const NOW = Date.parse('2026-11-11T06:40:00Z');
const SB = MODULES.find(m => m.id === 'sportsbook');
const SLOT = dueSlot(NOW, SB.minute, SB.everyHours, SB.hourOffset);
const DISPATCH = 'repos/misterplusev/job-radar/actions/workflows/sportsbook-deliver.yml/dispatches';

function fixture(env = {}, slotConclusion = 'success') {
  let stored = { paused: false, modules: {} };
  const state = { storage: { get: async () => structuredClone(stored), put: async (_, value) => { stored = structuredClone(value); }, getAlarm: async () => null, setAlarm: async () => {}, deleteAlarm: async () => {} },
    blockConcurrencyWhile: callback => callback() };
  const instance = new JobsScheduler(state, { GITHUB_TOKEN: 'fake', ...env });
  const calls = { dispatch: [], lookups: 0, runs: [], failDispatch: 0 };
  const scrapeRun = { id: 500, display_title: `${SB.prefix} ${SLOT}`, status: 'completed', conclusion: slotConclusion, updated_at: new Date(NOW - 60000).toISOString(), html_url: 'https://example/500' };
  instance.github = async (path, body) => {
    if (path === DISPATCH) {
      if (calls.failDispatch > 0) { calls.failDispatch--; throw new Error('GitHub 502 dispatches'); }
      calls.dispatch.push(body); return null;
    }
    if (path.includes('sportsbook-deliver.yml/runs')) { calls.lookups++; return { workflow_runs: calls.runs }; }
    if (path.includes('sportsbook-scrape.yml/runs')) return { workflow_runs: [scrapeRun] };
    return body ? null : { workflow_runs: [{ status: 'in_progress' }] };   // other modules: busy, never dispatched
  };
  return { instance, calls, value: () => stored };
}

test('the module declares one delivery workflow', () => {
  assert.deepEqual(SB.deliver, { repo: 'misterplusev/job-radar', workflow: 'sportsbook-deliver.yml', prefix: 'sportsbook-deliver' });
  assert.equal(MODULES.filter(m => m.deliver).length, 1);
});

test('with the switch off, a finished slot starts no delivery workflow', async () => {
  for (const env of [{}, { SPORTSBOOK_DELIVERY: 'off' }, { SPORTSBOOK_DELIVERY: 'ON' }, { SPORTSBOOK_DELIVERY: 'true' }]) {
    const { instance, calls } = fixture(env);
    await instance.tick('alarm', NOW); await instance.tick('alarm', NOW + 300000);
    assert.equal(calls.dispatch.length, 0);
  }
});

test('with the switch on, a finished slot starts delivery exactly once, labelled with the slot', async () => {
  const { instance, calls, value } = fixture({ SPORTSBOOK_DELIVERY: 'on' });
  for (let i = 0; i < 4; i++) await instance.tick('alarm', NOW + i * 300000);
  assert.equal(calls.dispatch.length, 1);
  assert.deepEqual(calls.dispatch[0], { ref: 'master', inputs: { scheduler_slot: SLOT, trigger_source: 'cloudflare' } });
  assert.equal(value().modules.sportsbook.status, 'success');
  assert.equal(value().modules.sportsbook.delivery_status, 'awaiting_run');
});

test('a failed or timed-out scrape still drains what was queued', async () => {
  for (const conclusion of ['failure', 'timed_out']) {
    const { instance, calls } = fixture({ SPORTSBOOK_DELIVERY: 'on' }, conclusion);
    await instance.tick('alarm', NOW);
    assert.equal(calls.dispatch.length, 1);
  }
});

test('a refused dispatch is retried once and then reported', async () => {
  const { instance, calls, value } = fixture({ SPORTSBOOK_DELIVERY: 'on' });
  calls.failDispatch = 5;
  for (let i = 0; i < 4; i++) await instance.tick('alarm', NOW + i * 300000);
  assert.equal(calls.dispatch.length, 0);
  assert.equal(value().modules.sportsbook.delivery_attempts, 2);
  assert.match(value().modules.sportsbook.error, /could not be started/);
});

test('the delivery run result is recorded, and a failed delivery is reported as a problem', async () => {
  const { instance, calls, value } = fixture({ SPORTSBOOK_DELIVERY: 'on' });
  await instance.tick('alarm', NOW);
  calls.runs = [{ id: 77, display_title: `sportsbook-deliver ${SLOT}`, status: 'in_progress', conclusion: null }];
  await instance.tick('alarm', NOW + 300000);
  assert.equal(value().modules.sportsbook.delivery_status, 'in_progress');
  calls.runs = [{ id: 77, display_title: `sportsbook-deliver ${SLOT}`, status: 'completed', conclusion: 'failure' }];
  const result = await instance.tick('alarm', NOW + 600000);
  assert.equal(result.modules.sportsbook.delivery_status, 'failure');
  assert.equal(result.modules.sportsbook.error, 'Delivery run 77 completed failure');
  assert.ok(instance.health(result, NOW + 600000).overdue.some(item => item.includes('Delivery run 77')));
  const lookups = calls.lookups;
  await instance.tick('alarm', NOW + 900000);
  assert.equal(calls.lookups, lookups);                 // failed lookups are throttled
  assert.equal(calls.dispatch.length, 1);               // and never re-sent by the scheduler
});

test('a successful delivery leaves the module healthy', async () => {
  const { instance, calls, value } = fixture({ SPORTSBOOK_DELIVERY: 'on' });
  await instance.tick('alarm', NOW);
  calls.runs = [{ id: 78, display_title: `sportsbook-deliver ${SLOT}`, status: 'completed', conclusion: 'success' }];
  await instance.tick('alarm', NOW + 300000);
  assert.equal(value().modules.sportsbook.delivery_status, 'success');
  assert.equal(value().modules.sportsbook.error, null);
});

test('a delivery that failed stays an error on every later tick, so the alert can fire', async () => {
  const { instance, calls, value } = fixture({ SPORTSBOOK_DELIVERY: 'on' });
  await instance.tick('alarm', NOW);                       // slot finished: delivery is started
  calls.runs = [{ id: 9, status: 'completed', conclusion: 'failure', display_title: `sportsbook-deliver ${SLOT}` }];
  for (let i = 1; i <= 4; i++) {
    await instance.tick('alarm', NOW + i * 300000);
    assert.match(value().modules.sportsbook.error || '', /Delivery run 9 completed failure/, `tick ${i}`);
    assert.equal(instance.health(value(), NOW + i * 300000).status, 'degraded', `tick ${i}`);
  }
});

test('a delivery that was started but never appears is reported after 15 minutes', async () => {
  const { instance, value } = fixture({ SPORTSBOOK_DELIVERY: 'on' });
  await instance.tick('alarm', NOW);
  await instance.tick('alarm', NOW + 300000);
  assert.equal(value().modules.sportsbook.error || null, null);
  await instance.tick('alarm', NOW + 20 * 60000);
  assert.match(value().modules.sportsbook.error || '', /no matching run/);
});

test('sportsbook module targets sportsbook-scrape.yml on misterplusev/job-radar', () => {
  assert.equal(SB.repo, 'misterplusev/job-radar');
  assert.equal(SB.workflow, 'sportsbook-scrape.yml');
  assert.equal(SB.prefix, 'sportsbook-scrape');
  assert.equal(SB.kind, undefined);
  assert.equal(SB.everyHours, 12);
  assert.equal(SB.hourOffset, 11);
});

test('a failed scrape preserves its scrape error even after delivery succeeds', async () => {
  const { instance, calls, value } = fixture({ SPORTSBOOK_DELIVERY: 'on' }, 'failure');
  await instance.tick('alarm', NOW);
  calls.runs = [{ id: 91, display_title: `sportsbook-deliver ${SLOT}`, status: 'completed', conclusion: 'success' }];
  await instance.tick('alarm', NOW + 300000);
  assert.equal(value().modules.sportsbook.delivery_status, 'success');
  assert.match(value().modules.sportsbook.error || '', /Run 500 completed failure/);
});

test('only same-slot delivery recovery clears the terminal failure and never sends again', async () => {
  const { instance, calls, value } = fixture({ SPORTSBOOK_DELIVERY: 'on' });
  await instance.tick('alarm', NOW);
  const fail = { id: 77, status: 'completed', conclusion: 'failure', display_title: 'sportsbook-deliver ' + SLOT };
  calls.runs = [fail];
  await instance.tick('alarm', NOW + 300000);
  calls.runs = [{ ...fail, id: 78, display_title: 'sportsbook-deliver manual', conclusion: 'success' }, fail];
  await instance.tick('alarm', NOW + 1200000);
  assert.equal(value().modules.sportsbook.delivery_status, 'failure');
  calls.runs.unshift({ ...fail, id: 79, conclusion: 'success' });
  await instance.tick('alarm', NOW + 2100000);
  const r = value().modules.sportsbook;
  assert.equal(r.delivery_status, 'success');
  assert.equal(r.previous_delivery_run_id, 77);
  assert.equal(r.delivery_run_id, 79);
  assert.equal(r.error, null);
  assert.equal(calls.dispatch.length, 1);
});
