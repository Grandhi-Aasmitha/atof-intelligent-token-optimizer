'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const Module=require('node:module');

test('status bar opens the usage menu and its validation console action',async()=>{
  const commands=new Map(),executed=[],subscriptions=[];
  let menu,bar,webview,tree;
  const vscode={
    StatusBarAlignment:{Right:1},QuickPickItemKind:{Separator:-1},
    TreeItemCollapsibleState:{None:0},TreeItem:class{constructor(label){this.label=label;}},
    workspace:{isTrusted:true,workspaceFolders:[],getConfiguration:()=>({get:(_key,fallback)=>fallback})},
    env:{remoteName:undefined,openExternal:async()=>{}},
    Uri:{parse:value=>value},
    MarkdownString:class{appendMarkdown(){}appendText(){}},
    commands:{registerCommand:(id,fn)=>{commands.set(id,fn);return {dispose(){}}},executeCommand:async(id,...args)=>{executed.push(id);if(commands.has(id))return commands.get(id)(...args)}},
    window:{
      createStatusBarItem:()=>bar={show(){},dispose(){}},
      createTreeView:id=>{tree=id;return{dispose(){}}},
      registerWebviewViewProvider:(id,provider)=>{webview={id,provider};return{dispose(){}}},
      createOutputChannel:()=>({appendLine(){},show(){},dispose(){}}),
      showQuickPick:async(items,options)=>{menu={items,options};return items.find(i=>i.action==='atof.showValidation')},
      showErrorMessage:()=>{}
    },
    EventEmitter:class{constructor(){this.event=()=>{}}fire(){}dispose(){}}
  };
  const client=require('../client'),originalRequest=client.request,originalLoad=Module._load;
  const managed=require('../managed-runtime'),originalDiscover=managed.discover;managed.discover=()=>null;
  client.request=async(_origin,route)=>route==='/v1/control'
    ?{available:true,settings:{enabled:true}}
    :{measurement:'retained_universal_mcp_context_estimate',latest:{before:12400,after:4800},windows:{one_day:{saved:7600},thirty_days:{saved:7600}}};
  Module._load=function(name,...args){return name==='vscode'?vscode:originalLoad.call(this,name,...args)};
  try{
    const extension=require('../extension');
    extension.activate({subscriptions,extensionPath:'.',workspaceState:{get(){},update(){}},globalState:{get(){},update(){}}});
    assert.equal(bar.command,'atof.showUsage');
    assert.equal(webview.id,'atof.controlCenter');assert.equal(tree,'atof.advancedControls');
    await commands.get(bar.command)();
    assert.match(menu.options.title,/ATOF · ON/);
    assert.equal(menu.items[0].label,'Latest estimated reduction: 61.3%');
    assert.deepEqual(menu.items.slice(1,4).map(i=>i.description),['12,400 tokens','4,800 tokens','7,600']);
    assert.equal(menu.items.find(i=>i.label==='Last 30 days (retained)').description,'7,600');
    assert.ok(menu.items.some(i=>i.action==='atof.connectUniversal'));
    assert.ok(menu.items.some(i=>i.action==='atof.toggleOptimization'));
    assert.ok(executed.includes('atof.showValidation'));
  }finally{
    for(const disposable of subscriptions)disposable.dispose();
    Module._load=originalLoad;client.request=originalRequest;managed.discover=originalDiscover;
    delete require.cache[require.resolve('../extension')];
  }
});
