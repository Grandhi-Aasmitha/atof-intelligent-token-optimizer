'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const Module=require('node:module');

test('status bar provides dedicated controls and retains the usage menu action',async()=>{
  const commands=new Map(),executed=[],subscriptions=[];
  let menu;const bars=[];
  const vscode={
    StatusBarAlignment:{Right:1},QuickPickItemKind:{Separator:-1},
    TreeItemCollapsibleState:{None:0},TreeItem:class{constructor(label){this.label=label;}},
    workspace:{isTrusted:true,workspaceFolders:[],getConfiguration:()=>({get:(_key,fallback)=>fallback})},
    env:{remoteName:undefined,openExternal:async()=>{}},
    Uri:{parse:value=>value},
    MarkdownString:class{appendMarkdown(){}appendText(){}},
    commands:{registerCommand:(id,fn)=>{commands.set(id,fn);return {dispose(){}}},executeCommand:async(id,...args)=>{executed.push(id);if(commands.has(id))return commands.get(id)(...args)}},
    window:{
      createStatusBarItem:(id)=>{const bar={id,show(){},dispose(){}};bars.push(bar);return bar;},
      createTreeView:()=>({dispose(){}}),
      registerWebviewViewProvider:()=>({dispose(){}}),
      createOutputChannel:()=>({appendLine(){},show(){},dispose(){}}),
      showQuickPick:async(items,options)=>{menu={items,options};return items.find(i=>i.action==='atof.showValidation')},
      showErrorMessage:()=>{}
    },
    EventEmitter:class{constructor(){this.event=()=>{}}fire(){}dispose(){}}
  };
  const client=require('../client'),originalRequest=client.request,originalLoad=Module._load;
  const managed=require('../managed-runtime'),originalDiscover=managed.discover;managed.discover=()=>null;
  client.request=async(_origin,route)=>route==='/health'?{status:'ok'}:route==='/v1/control'
    ?{available:true,settings:{enabled:true}}
    :{service:{analytics_enabled:true},history:[]};
  Module._load=function(name,...args){return name==='vscode'?vscode:originalLoad.call(this,name,...args)};
  try{
    const extension=require('../extension');
    extension.activate({subscriptions,extensionPath:'.',workspaceState:{get(){},update(){}},globalState:{get(){},update(){}}});
    assert.equal(bars.find(b=>b.id==='atof.globalStatus').command,'atof.toggleOptimization');
    assert.equal(bars.find(b=>b.id==='atof.selectedAgent').command,'atof.selectAgent');
    await commands.get('atof.showUsage')();
    assert.match(menu.options.title,/Copilot · ON/);
    assert.deepEqual(menu.items.slice(0,4).map(i=>i.description),['—','—','—','—']);
    assert.ok(menu.items.some(i=>i.action==='atof.connectUniversal'));
    assert.ok(menu.items.some(i=>i.action==='atof.toggleOptimization'));
    assert.ok(executed.includes('atof.showValidation'));
  }finally{
    for(const disposable of subscriptions)disposable.dispose();
    Module._load=originalLoad;client.request=originalRequest;managed.discover=originalDiscover;
    delete require.cache[require.resolve('../extension')];
  }
});
