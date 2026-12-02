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
