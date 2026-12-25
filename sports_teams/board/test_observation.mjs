import {test} from 'node:test'
import assert from 'node:assert/strict'
import { observedJob, fetchAllJobRows, filterJobs } from './job-board-core.mjs'
test('held and stale listings are separate from active and closed',()=>{
  const now=Date.parse('2026-12-25T02:00:00Z')
  const row={is_active:true,location:'Phoenix, AZ',last_seen_at:'2026-12-25T00:00:00Z'}
  const rows=[row,{...row,last_seen_at:null},{...row,last_seen_at:'2026-12-23T00:00:00Z'},{...row,is_active:false,retention_hold:true},{...row,is_active:false},{...row,last_seen_at:'2026-12-27T00:00:00Z'}].map(r=>observedJob(r,now))
  for (const [status,n] of Object.entries({active:1,closed:1,unconfirmed:4,all:6})) assert.equal(filterJobs(rows,{status,includeInternational:true}).length,n)
  assert.equal(rows[3].opening_state,'retention_hold')
  assert.equal(row.is_active,true)
})
test('default board request excludes closed history on every page',async()=>{
  let calls=0
  const rows=await fetchAllJobRows({url:'https://example.org',key:'public-test',table:'team_jobs',columns:'id,is_active,last_seen_at',activeOnly:true,fetchImpl:async(url)=>{
    assert.equal(new URL(url).searchParams.get('is_active'),'eq.true')
    return new Response(JSON.stringify(calls++?[]:[{id:1,is_active:true,last_seen_at:null}]))
  }})
  assert.equal(calls,2)
  assert.equal(rows[0].opening_state,'unconfirmed')
})
