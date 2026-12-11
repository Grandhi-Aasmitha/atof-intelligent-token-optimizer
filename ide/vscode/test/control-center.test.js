'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {buildRows,createProvider}=require('../control-center');

test('Control Center reports effective policy, estimates and evidence labels',()=>{
  const rows=buildRows({
    version:'0.18.0',runtime:{installed:true,connected:true,port:8091,version:'0.18.0'},
    copilot:{installed:true,registered:true,discovered:false},
    control:{available:true,settings:{enabled:false}},
    latest:{before_estimate:609,after_estimate:28,reduction_estimate:581,reduction_pct:95.4,
      features:[{id:'coding.error_context'}],timestamp_utc:'2026-12-10T10:00:00Z',
      delivery_label:'Hook replacement prepared; host acceptance unverified',fidelity_status:'passed'},
    verification:'PASS_LOCAL'
  });
  const byId=Object.fromEntries(rows.map(row=>[row.id,row]));
  assert.equal(byId.runtime.description,'Connected · port 8091 · 0.18.0');
  assert.equal(byId.policy.description,'OFF · transformations disabled');
  assert.equal(byId.tokens.description,'609 → 28 tokens');
  assert.match(byId.delivery.description,/host acceptance unverified/);
  assert.equal(byId.verify.description,'PASS_LOCAL');
  assert.equal(byId.connect.command,'atof.connectUniversal');
  assert.equal(byId['agent-codex'].description,'Unsupported or capability status unavailable');
  assert.equal(byId.validation.command,'atof.showValidation');
  assert.equal(byId.dashboard,undefined);
});

test('Agent status distinguishes registration, discovery and invocation',()=>{
  const rows=buildRows({agents:{clients:[{id:'codex_cli-1',agent:'codex'}],activity:[{client_id:'codex_cli-1',event:'tools_list'},{client_id:'codex_cli-1',event:'tools_call'}]}});
  assert.match(rows.find(row=>row.id==='agent-codex').description,/discovery observed · invocation observed/);
});

test('Available but unregistered hosts are marked setup required',()=>{
  const rows=buildRows({agentCapabilities:{codex:{surfaces:[{installed_host:'available'}]}}});
  assert.equal(rows.find(row=>row.id==='agent-codex').description,'Available · setup required');
});

test('Control Center provider returns refreshed, actionable tree items',async()=>{
  let calls=0;
  class Item{constructor(label){this.label=label;}}
  const vscode={EventEmitter:class{event=()=>{};fire(){}},TreeItem:Item,TreeItemCollapsibleState:{None:0}};
  const provider=createProvider(vscode,async()=>{calls++;return {version:'0.18.0'};});
  const items=await provider.getChildren();
  assert.equal(calls,1);
  assert.equal(items[0].label,'ATOF Team Edition');
  assert.equal(items.find(item=>item.id==='verify').command.command,'atof.verify');
  provider.refresh();
  await provider.getChildren();
  assert.equal(calls,2);
});

test('disconnected runtime cannot present enabled policy as ON',()=>{
 const row=buildRows({runtime:{connected:false},control:{available:true,settings:{enabled:true}}}).find(r=>r.id==='policy');
 assert.match(row.description,/UNAVAILABLE/);assert.equal(row.command,undefined);
});
test('enterprise OFF is distinct from local OFF',()=>{
 const row=buildRows({runtime:{connected:true},control:{available:true,settings:{enabled:false},enterprise_policy:{managed:true,enabled:false,reason:'lease_unavailable'}}}).find(r=>r.id==='policy');
 assert.match(row.description,/BLOCKED.*lease unavailable/);assert.equal(row.command,undefined);
});
