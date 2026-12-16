'use strict';
const {randomBytes}=require('node:crypto');
const AGENTS=Object.freeze({copilot:'GitHub Copilot',codex:'Codex',claude:'Claude Code'});
const CONNECT=Object.freeze({copilot:'atof.connectUniversal',codex:'atof.connectCodex',claude:'atof.connectClaudeCode'});
const COMMANDS=Object.freeze({console:'atof.showValidation',repair:'atof.startRuntime',python:'atof.setupApprovedPython',usage:'atof.showUsage',test:'atof.validateLocal',diagnostics:'atof.diagnostics',advanced:'atof.advancedControls.focus'});
function html(){
 const nonce=randomBytes(24).toString('hex');
 return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
 <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'nonce-${nonce}'; script-src 'nonce-${nonce}'; connect-src 'none'; base-uri 'none'; form-action 'none'">
 <style nonce="${nonce}">
 *{box-sizing:border-box}body{padding:14px;margin:0;color:var(--vscode-foreground);font:var(--vscode-font-size) var(--vscode-font-family);line-height:1.45}h1{font-size:20px;margin:0}h2{font-size:13px;margin:0 0 8px}.muted{color:var(--vscode-descriptionForeground);font-size:12px}.row{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:6px 0}.row span:last-child{text-align:right}section{border-top:1px solid var(--vscode-panel-border);padding:14px 0}header{margin-bottom:14px}.metric{font-size:28px;font-weight:650;letter-spacing:-.7px}progress{width:100%;height:8px;accent-color:var(--vscode-button-background);margin:6px 0 12px}button,select{font:inherit;color:var(--vscode-button-foreground);border:1px solid var(--vscode-button-border,transparent);border-radius:4px;cursor:pointer}button:focus-visible,select:focus-visible,summary:focus-visible{outline:2px solid var(--vscode-focusBorder)}button:disabled,select:disabled{opacity:.5;cursor:default}button.action{width:100%;padding:7px 8px;margin:4px 0;background:var(--vscode-button-secondaryBackground);color:var(--vscode-button-secondaryForeground)}button.primary{background:var(--vscode-button-background);color:var(--vscode-button-foreground)}select{width:100%;background:var(--vscode-dropdown-background);color:var(--vscode-dropdown-foreground);padding:7px}.switch{width:46px;height:25px;border-radius:16px;padding:3px;background:var(--vscode-input-background);border:1px solid var(--vscode-descriptionForeground);display:flex;align-items:center;flex:none}.switch span{width:17px;height:17px;border-radius:50%;background:var(--vscode-foreground)}.switch[aria-checked="true"]{background:var(--vscode-button-background)}.switch[aria-checked="true"] span{transform:translateX(20px);background:white}summary{cursor:pointer}.warning{color:var(--vscode-editorWarning-foreground);overflow-wrap:anywhere} [hidden]{display:none!important}
 </style></head><body>
 <header><h1>ATOF</h1><div class="muted">Compact usage · v${require('./package.json').version}</div></header>
 <section><div class="row"><div><h2>Token optimization</h2><span id="status" role="status">Checking…</span></div><button id="toggle" class="switch" role="switch" aria-label="ATOF optimization" aria-checked="false" disabled><span></span></button></div></section>
 <section><h2>Latest estimated reduction</h2><div id="reduction" class="metric">—</div><progress id="bar" max="100" value="0" hidden aria-label="Estimated reduction"></progress>
 <div class="row"><span>Original tokens</span><strong id="before">—</strong></div><div class="row"><span>Optimized tokens</span><strong id="after">—</strong></div><div class="row"><span>Tokens reduced</span><strong id="saved">—</strong></div>
 <div class="muted">Retained context estimates; model use and billed savings unverified.</div>
 </section><section><h2>Usage history</h2><div class="row"><span>Last 24 hours</span><strong id="day">—</strong></div><div class="row"><span>Last 7 days</span><strong id="week">—</strong></div><div class="row"><span>Last 30 days</span><strong id="month">—</strong></div><div class="muted">Retained totals may be partial.</div></section>
 <section><h2>AI agent</h2><select id="agent" aria-label="Agent for connection setup" disabled><option value="copilot">GitHub Copilot</option><option value="codex">Codex</option><option value="claude">Claude Code</option><option disabled>Gemini (unsupported)</option></select><div class="muted">Selects setup, not the native chat provider.</div></section>
 <section><h2>Runtime</h2><p id="runtime" role="status">Checking…</p><button class="action" id="repair" hidden>Start / repair runtime</button><button class="action" id="python" hidden>Set up approved Python runtime</button><button class="action primary" id="console">View Console</button></section>
 <details><summary>Settings</summary><button class="action" id="connect">Connect selected agent</button><button class="action" id="usage">Usage summary</button><button class="action" id="test">Validate locally</button><button class="action" id="diagnostics">Diagnostics</button><button class="action" id="advanced">Advanced controls</button></details><p class="warning" id="notice" role="status"></p>
 <script nonce="${nonce}">'use strict';
 const host=acquireVsCodeApi(),el=id=>document.getElementById(id);let state=null,busy=false;
 function render(){if(!state)return;const s=state;el('status').textContent='ATOF '+s.label;el('toggle').disabled=busy||s.enabled===null;el('toggle').setAttribute('aria-checked',String(s.enabled===true));
 for(const id of ['before','after','saved','day','week','month','reduction'])el(id).textContent=s.usage[id]||'—';
 const pct=Number.parseFloat(s.usage.reduction);el('bar').hidden=!Number.isFinite(pct);el('bar').value=Number.isFinite(pct)?pct:0;
 el('runtime').textContent=s.runtime;el('repair').hidden=s.connected;el('python').hidden=s.connected;el('agent').value=s.agent;el('agent').disabled=busy;
 el('connect').disabled=busy||!s.connected;el('test').disabled=busy||!s.connected;
 for(const id of ['repair','python','console','usage','diagnostics','advanced'])el(id).disabled=busy;
 }
 function send(action,extra={}){if(busy)return;busy=true;el('notice').textContent='';render();host.postMessage({action,...extra});}
 el('toggle').onclick=()=>{if(state&&state.enabled!==null)send('toggle',{expected:state.enabled});};
 el('agent').onchange=()=>send('select',{agent:el('agent').value});
 for(const id of ['repair','python','console','connect','usage','test','diagnostics','advanced'])el(id).onclick=()=>send(id);
 window.addEventListener('message',e=>{const m=e.data;if(m?.type==='state'){state=m.state;render();}if(m?.type==='done'){busy=false;el('notice').textContent=m.ok?'':'Action not confirmed. Check the console or retry.';render();}});
 host.postMessage({action:'ready'});
 </script></body></html>`;
}
function valid(m){
 if(!m||typeof m!=='object'||Array.isArray(m))return false;
 const keys=Object.keys(m).sort().join(',');
 if(m.action==='select')return keys==='action,agent'&&typeof m.agent==='string'&&Object.hasOwn(AGENTS,m.agent);
 if(m.action==='toggle')return keys==='action,expected'&&typeof m.expected==='boolean';
 return keys==='action'&&(m.action==='ready'||m.action==='connect'||Object.hasOwn(COMMANDS,m.action));
}
function createProvider(vscode,read,actions){
 let view=null,disposables=[],busy=false,disposed=false;
 function post(message){if(view&&!disposed)try{Promise.resolve(view.webview.postMessage(message)).catch(()=>{});}catch(_){}}
 function refresh(){post({type:'state',state:read()});}
 async function receive(m){
  if(disposed||!valid(m))return;
  if(m.action==='ready'){refresh();return;}
  if(busy||view?.visible===false){post({type:'done',ok:false});return;}
  busy=true;let ok=false;
  try{
   const s=read();
   if(m.action==='toggle'){if(s.enabled===null||s.enabled!==m.expected)throw Error('Stale control');ok=await actions.toggle(m.expected)===true;}
   else if(m.action==='select'){await actions.select(m.agent);ok=true;}
   else if(m.action==='connect'){if(!s.connected||!Object.hasOwn(CONNECT,s.agent))throw Error('Runtime unavailable');await vscode.commands.executeCommand(CONNECT[s.agent]);ok=true;}
   else{if(m.action==='test'&&!s.connected)throw Error('Runtime unavailable');await vscode.commands.executeCommand(COMMANDS[m.action]);ok=true;}
  }catch(_){}finally{busy=false;refresh();post({type:'done',ok});}
 }
 function detach(){for(const d of disposables)d.dispose();disposables=[];view=null;}
 return {resolveWebviewView(v){detach();view=v;v.webview.options={enableScripts:true,enableCommandUris:false,localResourceRoots:[]};disposables.push(v.webview.onDidReceiveMessage(receive),v.onDidDispose(detach));if(v.onDidChangeVisibility)disposables.push(v.onDidChangeVisibility(refresh));v.webview.html=html();},refresh,dispose(){disposed=true;detach();}};
}
module.exports={html,valid,createProvider,AGENTS};
