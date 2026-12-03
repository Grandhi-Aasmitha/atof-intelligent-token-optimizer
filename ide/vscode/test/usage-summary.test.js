'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {summary}=require('../usage-summary');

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
