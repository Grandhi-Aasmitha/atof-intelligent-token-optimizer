'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {html,valid,createWebviewProvider}=require('../quick-webview');
function policy(on){return {available:true,settings:{enabled:on},agent_states:Object.fromEntries(['copilot','codex','claude'].map(a=>[a,{local_enabled:true,effective_enabled:on}]))};}
function view(){
 let handler;const messages=[];const v={visible:true,messages,webview:{postMessage(m){messages.push(m);return Promise.resolve(true);},
 onDidReceiveMessage(fn){handler=fn;return{dispose(){}}}},onDidDispose(){return{dispose(){}}}};
 v.send=m=>handler(m);return v;
}
test('both contributed controls are webviews, advanced native tree is collapsed',()=>{
 const views=require('../package.json').contributes.views;
 assert.equal(views['atof-control-center'][0].type,'webview');
 assert.equal(views['atof-quick-controls'][0].type,'webview');
 assert.equal(views['atof-control-center'][1].visibility,'collapsed');
});
test('static UI has nonce CSP, real switches and no Gemini enablement',()=>{
 const page=html(),nonce=/script-src 'nonce-([a-f0-9]+)'/.exec(page)[1];
 assert.match(page,/default-src 'none'/);assert.match(page,/connect-src 'none'/);
 assert.ok(page.includes('<script nonce="'+nonce+'">'));assert.notEqual(html(),page);
 assert.match(page,/role="switch"/);assert.match(page,/value="gemini" disabled/);
 assert.match(page,/Settings/);assert.ok(!page.includes('__NONCE__'));
 assert.ok(!valid({action:'exec',command:'workbench.action.terminal.new'}));
 assert.ok(!valid({action:'select',agent:'gemini'}));
 assert.ok(!valid({action:'select',agent:['codex']}));
 assert.ok(!page.includes(' style='));
 assert.ok(!valid({action:'toggle',expected:'true'}));
 assert.ok(!valid({action:'console',command:'evil'}));
});
test('two panels stay synchronized; stale policy and unsupported agents cannot mutate',async()=>{
 let control=policy(true),agent='copilot',changes=0,commands=[];
 const provider=createWebviewProvider({commands:{executeCommand:async c=>commands.push(c)}},()=>({control,agent}),{
  select:async a=>{agent=a;},toggle:async expected=>{changes++;control=policy(!expected);},
  toggleAgent:async(a,expected)=>{changes++;control.agent_states[a]={local_enabled:!expected,effective_enabled:!expected};}});
 const l=view(),r=view();provider.left.resolveWebviewView(l);provider.right.resolveWebviewView(r);
 assert.deepEqual(l.webview.options,{enableScripts:true,enableCommandUris:false,localResourceRoots:[]});
 await l.send({action:'ready'});await r.send({action:'ready'});
 assert.equal(l.messages.at(-1).state.right,false);assert.equal(r.messages.at(-1).state.right,true);
 await l.send({action:'select',agent:'gemini'});assert.equal(agent,'copilot');
 await l.send({action:'select',agent:'codex'});assert.equal(agent,'codex');assert.equal(r.messages.at(-1).state.agent,'codex');
 await r.send({action:'toggleAgent',agent:'copilot',expected:true});assert.equal(changes,0);
 await r.send({action:'toggle',expected:false});assert.equal(changes,0);
 await r.send({action:'toggleAgent',agent:'codex',expected:true});assert.equal(changes,1);
 assert.equal(l.messages.at(-1).state.scoped.label,'OFF');
 await l.send({action:'toggle',expected:true});assert.equal(changes,2);
 assert.equal(r.messages.at(-1).state.global.label,'OFF');
 await r.send({action:'toggleAgent',agent:'codex',expected:false});assert.equal(changes,2);
 control=null;provider.refresh();assert.equal(l.messages.at(-1).state.connected,false);assert.equal(l.messages.at(-1).state.global.label,'UNAVAILABLE');
 await l.send({action:'toggle',expected:false});assert.equal(changes,2);
 await l.send({action:'console'});assert.deepEqual(commands,['atof.showValidation']);
 provider.dispose();
});
test('duplicate concurrent messages do not double-toggle',async()=>{
 let control=policy(true),calls=0,release;
 const wait=new Promise(resolve=>{release=resolve});
 const p=createWebviewProvider({commands:{}},()=>({control,agent:'codex'}),{
  toggle:async()=>{calls++;await wait;control=policy(false);}
 });
 const v=view();p.right.resolveWebviewView(v);const first=v.send({action:'toggle',expected:true});
 await v.send({action:'toggle',expected:true});assert.equal(calls,1);release();await first;
 assert.equal(v.messages.at(-1).ok,true);p.dispose();
});
