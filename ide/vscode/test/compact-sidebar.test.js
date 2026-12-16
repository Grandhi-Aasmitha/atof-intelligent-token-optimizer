'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {html,valid,createProvider}=require('../compact-sidebar');
test('default compact view has token metrics, recovery buttons and nonce security',()=>{
 const p=require('../package.json').contributes.views['atof-control-center'];
 assert.equal(p[0].type,'webview');assert.equal(p[1].visibility,'collapsed');
 const page=html();assert.match(page,/default-src 'none'/);assert.match(page,/connect-src 'none'/);
 assert.match(page,/Original tokens/);assert.match(page,/Optimized tokens/);assert.match(page,/Start \/ repair runtime/);
 assert.ok(!valid({action:'toggle',expected:'true'}));assert.ok(!valid({action:'select',agent:'gemini'}));assert.ok(!valid({action:'console',command:'evil'}));
});
test('sidebar sends real confirmed metrics and refuses stale or unavailable toggle',async()=>{
 let state={enabled:true,label:'ON',connected:true,agent:'copilot',usage:{before:'100',after:'40',saved:'60',reduction:'60.0%'}},calls=0,commands=[],receive;
 const messages=[],p=createProvider({commands:{executeCommand:async c=>commands.push(c)}},()=>state,{toggle:async expected=>{calls++;state={...state,enabled:!expected,label:'OFF'};return true;},select:async agent=>{state={...state,agent};}});
 p.resolveWebviewView({visible:true,webview:{postMessage:m=>messages.push(m),onDidReceiveMessage:fn=>{receive=fn;return{dispose(){}}}},onDidDispose:()=>({dispose(){}})});
 await receive({action:'ready'});assert.equal(messages.at(-1).state.usage.saved,'60');
 await receive({action:'toggle',expected:false});assert.equal(calls,0);
 await receive({action:'toggle',expected:true});assert.equal(calls,1);
 await receive({action:'select',agent:'codex'});await receive({action:'connect'});assert.deepEqual(commands,['atof.connectCodex']);
 state={...state,enabled:null,connected:false};await receive({action:'toggle',expected:false});await receive({action:'connect'});assert.equal(calls,1);assert.equal(commands.length,1);
 await receive({action:'repair'});assert.equal(commands.at(-1),'atof.startRuntime');p.dispose();
});
