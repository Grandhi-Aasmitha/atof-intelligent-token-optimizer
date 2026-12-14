'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {state,readControl,changeControl}=require('../control-state');
const control=enabled=>({available:true,settings:{enabled}});
test('strict control state distinguishes local off, malformed, and centrally blocked',()=>{
 assert.equal(state(control(true)).label,'ON');assert.equal(state(control(false)).label,'OFF');
 for(const invalid of [null,{},control('false'),control(1),{available:false,settings:{enabled:true}}])assert.equal(state(invalid).label,'UNAVAILABLE');
 assert.equal(state({...control(false),enterprise_policy:{managed:true,enabled:false,reason:'lease_unavailable'}}).label,'BLOCKED');
});
test('ON/OFF change requires healthy engine, acknowledged write and fresh readback',async()=>{
 let enabled=false,writes=0;
 const api=async(route,method,body,headers)=>{if(route==='/health')return {status:'ok'};if(method==='PUT'){assert.equal(headers['X-ATOF-Control'],'1');enabled=body.enabled;writes++;}return control(enabled);};
 assert.equal((await changeControl(api)).label,'ON');assert.equal((await changeControl(api)).label,'OFF');assert.equal(writes,2);
});
test('unhealthy engine and central restriction cannot turn ON',async()=>{
 await assert.rejects(readControl(async()=>({status:'bad'})),/health check/);
 let writes=0;
 await assert.rejects(changeControl(async(route,method)=>{if(method==='PUT')writes++;return route==='/health'?{status:'ok'}:{...control(false),enterprise_policy:{managed:true,enabled:false}};}),/enterprise policy/);
 assert.equal(writes,0);
});
test('unconfirmed write/readback is never success',async()=>{
 await assert.rejects(changeControl(async(route)=>route==='/health'?{status:'ok'}:control(false)),/not confirmed/);
 await assert.rejects(changeControl(async(route,method)=>route==='/health'?{status:'ok'}:control(method==='PUT')),/changed before confirmation/);
});

test('selected agent switch reads back and cannot override global OFF',async()=>{
 const {changeAgentControl,agentState}=require('../control-state');
 const c={available:true,settings:{enabled:true},agent_states:{codex:{local_enabled:true,effective_enabled:true},claude:{local_enabled:true,effective_enabled:true}}};
 let writes=0;
 const api=async(route,method,body)=>{
   if(route==='/health')return {status:'ok'};
   if(method==='PUT'){assert.equal(route,'/v1/control/agents/codex');writes++;c.agent_states.codex={local_enabled:body.enabled,effective_enabled:body.enabled}}
   return c;
 };
 assert.equal((await changeAgentControl(api,'codex')).label,'OFF');
 assert.equal(agentState(c,'claude').label,'ON');
 c.settings.enabled=false;c.agent_states.codex.effective_enabled=false;c.agent_states.claude.effective_enabled=false;
 await assert.rejects(changeAgentControl(api,'codex'),/disabled/);assert.equal(writes,1);
});

test('stale webview expected policy is rejected without writing',async()=>{
 const {changeControl,changeAgentControl}=require('../control-state');let writes=0;
 const api=async(route,method)=>{if(method==='PUT')writes++;return route==='/health'?{status:'ok'}:{available:true,settings:{enabled:true},agent_states:{codex:{local_enabled:true,effective_enabled:true}}}};
 await assert.rejects(changeControl(api,false),/changed/);
 await assert.rejects(changeAgentControl(api,'codex',false),/changed/);
 assert.equal(writes,0);
});
