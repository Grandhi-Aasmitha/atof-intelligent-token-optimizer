'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const q=require('../quick-controls');
const policy=enabled=>({available:true,settings:{enabled},agent_states:{
  copilot:{local_enabled:true,effective_enabled:enabled},
  codex:{local_enabled:false,effective_enabled:false},
  claude:{local_enabled:true,effective_enabled:enabled}}});
test('right sidebar and left activity bar are independently contributed',()=>{
 const pkg=require('../package.json');
 assert.equal(pkg.engines.vscode,'^1.106.0');
 assert.equal(pkg.contributes.viewsContainers.activitybar[0].id,'atof-control-center');
 assert.equal(pkg.contributes.viewsContainers.secondarySidebar[0].id,'atof-quick-controls');
 assert.equal(pkg.contributes.views['atof-quick-controls'][0].id,'atof.quickControls');
});
test('global and selected-agent switches are independent and use effective policy',()=>{
 const c=policy(true),r=q.rows(c,'codex');
 assert.equal(r[0].label,'ATOF ON');assert.equal(r[0].command,'atof.toggleOptimization');
 assert.equal(r[1].label,'Agent: Codex');assert.equal(r[1].command,'atof.selectAgent');
 assert.equal(r[2].label,'Codex OFF');assert.equal(r[2].command,'atof.toggleCurrentAgent');
 assert.equal(q.rows(c,'claude')[2].label,'Claude Code ON');
 assert.equal(q.rows(policy(false),'claude')[2].command,undefined);
 assert.equal(q.describe(null,'codex').global.label,'UNAVAILABLE');
 assert.equal(q.rows(null,'codex')[0].command,undefined);
 assert.equal(q.rows(null,'codex')[1].command,'atof.selectAgent');
 assert.equal(q.selectedAgent('invalid'),'copilot');
 const blocked={...policy(false),enterprise_policy:{managed:true,enabled:false,reason:'lease_unavailable'}};
 assert.equal(q.rows(blocked,'codex')[0].label,'ATOF BLOCKED');
 assert.equal(q.rows(blocked,'codex')[0].command,undefined);
});
test('old backend without scope does not show agent ON',()=>{
 const c={available:true,settings:{enabled:true}};
 assert.equal(q.describe(c,'codex').scoped.label,'UNAVAILABLE');
 assert.equal(q.rows(c,'codex')[2].command,undefined);
});
test('native tree provider updates after selection and policy changes',()=>{
 let current={control:policy(true),agent:'copilot'},events=0;
 const v={EventEmitter:class{event=()=>{};fire(){events++}dispose(){}},TreeItem:class{constructor(label){this.label=label}},TreeItemCollapsibleState:{None:0}};
 const provider=q.createQuickProvider(v,()=>current);
 assert.equal(provider.getChildren()[1].label,'Agent: GitHub Copilot');
 current={control:policy(false),agent:'codex'};provider.refresh();
 assert.equal(events,1);
 assert.equal(provider.getChildren()[0].label,'ATOF OFF');
 assert.equal(provider.getChildren()[2].command,undefined);
 provider.dispose();
});
