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
  assert.equal(byId.dashboard.command,'atof.openDashboard');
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
