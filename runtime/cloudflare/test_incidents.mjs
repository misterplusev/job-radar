import test from 'node:test';
import assert from 'node:assert/strict';
import {JobsScheduler,sportsbookStatus} from './worker.mjs';
test('a second feed does not wait six hours behind a different incident',async()=>{
 const scheduler=Object.create(JobsScheduler.prototype),state={},sent=[];
 let overdue=['robotics: failed'];
 scheduler.health=()=>({status:'degraded',overdue});
 scheduler.notify=async text=>{sent.push(text);return {message_id:'fixture'}};
 for(let i=0;i<6;i++){if(i===3)overdue.push('tech: failed');await scheduler.alert(state,1000000+i*300000)}
 assert.equal(sent.length,2);
 assert.match(sent[1],/tech: failed/);
 assert.doesNotMatch(sent[1],/robotics: failed/);
 overdue=['robotics: failed'];
 await scheduler.alert(state,2900000);
 assert.match(sent[2],/recovered for tech/);
 assert.ok(state.incidents.robotics);
 assert.ok(!state.incidents.tech);
});
test('one complete and timely sportsbook run is required for health',()=>{
 const now=Date.now(),stamp=new Date(now).toISOString();
 const rows=Array.from({length:24},(_,i)=>({provider:'source'+i,run_id:'r',status:i?'success':'empty',job_count:i?1:0,started_at:stamp,finished_at:stamp}));
 assert.equal(sportsbookStatus(rows,now).jobs_observed,23);
 assert.equal(sportsbookStatus(rows,now).healthy,true);
 for(const change of [{provider:'source1'},{run_id:'before'},{finished_at:null},{status:'error'},{status:'success'}]){
   assert.equal(sportsbookStatus([{...rows[0],...change},...rows.slice(1)],now).healthy,false);
 }
 assert.equal(sportsbookStatus(rows,now+15*3600000).healthy,false);
});

test('worker uses encoded run projection and safe diagnostics for failures',async t=>{
 const n=Date.now(), stamp=new Date(n).toISOString();
 const worker=Object.create(JobsScheduler.prototype);
 worker.env={SUPABASE_URL:'https://alxgteasytezekyunyjk.supabase.co',SUPABASE_ANON_KEY:'fixture'};
 const rows=Array.from({length:24},(_,i)=>({provider:'p'+i,run_id:'cycle',status:i?'success':'empty',job_count:i?1:0,started_at:stamp,finished_at:stamp}));
 let requested,redirect;
 t.mock.method(globalThis,'fetch',async (u,opts)=>{requested=u;redirect=opts.redirect;return Response.json(rows)});
 const full=await worker.observeProviders(n);
 assert.ok(requested.includes('metadata-%3E%3Erun_id'));
 assert.equal(full.healthy,true);
 assert.equal(redirect,'manual');
 globalThis.fetch.mock.mockImplementation(async()=>Response.redirect('https://example.invalid/',302));
 const redirected=await worker.observeProviders(n);
 assert.equal(redirected.healthy,false);
 assert.equal(redirected.reason,'projection_redirect');
 globalThis.fetch.mock.mockImplementation(async()=>new Response('private-detail',{status:403}));
 const failed=await worker.observeProviders(n);
 assert.equal(failed.healthy,false);
 assert.equal(failed.http,403);
 assert.ok(!JSON.stringify(failed).includes('private-detail'));
});

import {currentSportsbookProof} from './worker.mjs';
test('a failed new slot never inherits the previous healthy provider cycle',()=>{
 const cycle={healthy:true,status:'healthy',last_run_end:'2026-12-24T23:01:50Z'};
 const state={status:'success',delivery_status:'success',slot:'2026-12-25T11:00:00.000Z'};
 const fresh={...cycle,last_run_end:'2026-12-25T11:14:22Z'};
 assert.equal(currentSportsbookProof(cycle,state).healthy,false);
 assert.equal(currentSportsbookProof(fresh,{...state,status:'failure'}).healthy,false);
 assert.equal(currentSportsbookProof(fresh,{...state,delivery_status:'awaiting_run'}).healthy,false);
 assert.equal(currentSportsbookProof(fresh,undefined).healthy,false);
 assert.equal(currentSportsbookProof(fresh,state).healthy,true);
 assert.equal(currentSportsbookProof({...fresh,healthy:false,status:'degraded'},state).healthy,false);
});
