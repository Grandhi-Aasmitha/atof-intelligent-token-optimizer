'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {summary}=require('../usage-summary');
test('empty usage never invents quotas or zero savings',()=>{
  assert.equal(summary(null).five,'—');
  assert.equal(summary({measurement:'retained_universal_mcp_context_estimate',windows:{five_hours:{saved:null}},latest:null}).week,'—');
});
test('format observed estimates',()=>{
  const s=summary({measurement:'retained_universal_mcp_context_estimate',windows:{five_hours:{saved:1234},seven_days:{saved:2000}},latest:{before:100,after:20,reduction_pct:80},retained_events:9});
  assert.equal(s.five,'1,234');assert.equal(s.week,'2,000');assert.equal(s.latest,'100 → 20');assert.equal(s.reduction,'80.0%');
});

test('summarizes only recorded Copilot candidates in each time window',()=>{
  const now=Date.parse('2026-12-02T12:00:00Z');
  const candidate=(timestamp,saved)=>({agent:'copilot',source_kind:'agent_tool',delivery_status:'payload_returned_to_client',
    timestamp_utc:timestamp,before_estimate:100,after_estimate:100-saved,reduction_estimate:saved,reduction_pct:saved});
  const recent=candidate('2026-12-02T11:00:00Z',25);
  const older=candidate('2026-11-30T12:00:00Z',10);
  const observed={agent:'copilot',source_kind:'agent_tool',delivery_status:'observed_only',native_event:'postToolUse'};
  const testRecord={...recent,source_kind:'developer_test'};
  const s=summary({service:{analytics_enabled:true},history:[observed,recent,older,testRecord]},now);
  assert.equal(s.five,'25');assert.equal(s.week,'35');
  assert.equal(s.latest,'100 → 75');assert.equal(s.reduction,'25%');
  assert.match(s.note,/provider savings unverified/);
});

test('does not present incomplete or unavailable history as a window total',()=>{
  assert.equal(summary(null).five,'—');
  const record={agent:'copilot',source_kind:'agent_tool',delivery_status:'payload_returned_to_client',
    timestamp_utc:'2026-12-02T11:00:00Z',before_estimate:100,after_estimate:75,reduction_estimate:25,reduction_pct:25};
  const state={service:{analytics_enabled:true},history:Array(200).fill(record)};
  const s=summary(state,Date.parse('2026-12-02T12:00:00Z'));
  assert.equal(s.five,'—');assert.equal(s.week,'—');
  assert.match(s.note,/incomplete/);
  assert.equal(summary({service:{analytics_enabled:true},history:[]}).latest,'—');
});

const {compactUsage}=require('../usage-summary');
const sharedUsage=(latest)=>({measurement:'retained_universal_mcp_context_estimate',latest,windows:{five_hours:{saved:7600},seven_days:{saved:9000}}});
test('compact view shows before, after, difference and computed percentage',()=>{
  const s=compactUsage(sharedUsage({before:12400,after:4800,reduction_pct:99}));
  assert.equal(s.before,'12,400');assert.equal(s.after,'4,800');
  assert.equal(s.saved,'7,600');assert.equal(s.reduction,'61.3%');
  assert.equal(s.progress,'██████░░░░');
  assert.equal(s.five,'7,600');assert.equal(s.week,'9,000');
});
test('compact view handles zero reduction and zero denominator',()=>{
  assert.equal(compactUsage(sharedUsage({before:100,after:100})).reduction,'0.0%');
  const zero=compactUsage(sharedUsage({before:0,after:0}));
  assert.equal(zero.saved,'0');assert.equal(zero.reduction,'—');
});
test('compact view never fabricates data from malformed or unrelated reports',()=>{
  for(const latest of [null,{before:10,after:11},{before:10,after:-1},{before:'10',after:1},{before:10.1,after:1}]){
    const s=compactUsage(sharedUsage(latest));
    assert.equal(s.saved,'—');assert.equal(s.reduction,'—');
  }
  assert.equal(compactUsage({latest:{before:100,after:1}}).before,'—');
});

test('daily and monthly statistics use only explicit shared window totals',()=>{
  const data=sharedUsage({before:100,after:40});
  assert.equal(compactUsage(data).day,'—');
  assert.equal(compactUsage(data).month,'—');
  data.windows.one_day={saved:12345};data.windows.thirty_days={saved:98765};
  assert.equal(compactUsage(data).day,'12,345');
  assert.equal(compactUsage(data).month,'98,765');
});
