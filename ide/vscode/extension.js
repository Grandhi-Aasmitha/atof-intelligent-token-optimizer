'use strict';
const vscode=require('vscode');
const path=require('node:path');
const fs=require('node:fs');
const {localOrigin,request}=require('./client');
const {buildRequest,acceptPrepared}=require('./owned');
const validation=require('./console-validation');
const policy=require('./control-state');
const {readContext,TOOL_NAME}=require('./chat-tool');
const native=require('./native-setup');
const universal=require('./universal-setup');
const managed=require('./managed-runtime');
const {createProvider}=require('./control-center');
const quick=require('./quick-controls');
const {createWebviewProvider}=require('./quick-webview');
const {compactUsage:usageSummary}=require('./usage-summary');
const {claim:claimNotification}=require('./notification-dedupe');
const config=()=>vscode.workspace.getConfiguration('atof');
// The old default was http://127.0.0.1:8081. The new wizard saves the selected port.
const origin=()=>managed.discover()?.origin||localOrigin(config().get('apiUrl','http://127.0.0.1:8080'));
const api=async(route,method,payload,headers)=>{trustedLocal();const found=managed.discover();const ready=found?await managed.ensure():null;if(found&&!ready)throw Error('Managed runtime disappeared');return request(ready?ready.origin:origin(),route,method,payload,headers)};
const budget=()=>config().get('tokenBudget',1600);
function trustedLocal() {
  if (!vscode.workspace.isTrusted || vscode.env.remoteName) throw Error('ATOF requires a trusted local VS Code workspace');
}
function safeError(message) { vscode.window.showErrorMessage('ATOF: '+message); }
let validationOutput;
let lastStatusLine=null;
function noteStatus(line){if(line!==lastStatusLine){validationOutput?.appendLine(line);lastStatusLine=line;}}
function runtimeFailure(error){
  try{
    const runtime=managed.discover();
    if(runtime?.state==='incomplete')return 'Managed runtime is registered but its executable is missing. Run ATOF: Start or Resume Runtime to repair it, or Set Up Approved Python Runtime when administrator policy is configured.';
    if(runtime?.state==='suspended')return 'Managed runtime is suspended. Run ATOF: Start or Resume Runtime.';
    if(runtime?.state==='incompatible')return 'Managed runtime version is incompatible. Run ATOF: Check for Runtime Updates.';
    if(!runtime)return String(error?.message||'No managed runtime is registered; check the configured local engine.');
  }catch(discoveryError){return String(discoveryError.message||'Managed runtime discovery failed.');}
  return String(error?.message||'Local optimization engine is unavailable.');
}
function emitValidation(report,show=false){if(validationOutput){validationOutput.appendLine(JSON.stringify(report,null,2));if(show)validationOutput.show(true);}}
async function readUsage(){try{return usageSummary(await api('/v1/universal/usage'))}catch(_){return usageSummary(null)}}
function usageTooltip(enabled,s,label){
  const md=new vscode.MarkdownString();
  md.isTrusted={enabledCommands:['atof.showValidation','atof.connectUniversal','atof.toggleOptimization','atof.showQuickControls','atof.showUsage']};
  md.appendMarkdown('**ATOF · Token Optimization**\n\n');
  md.appendText('Local engine · '+(label||(enabled===null?'Service unavailable':enabled?'ON':'OFF'))+' · agent delivery verified separately');
  md.appendMarkdown('\n\n---\n\n');
  md.appendMarkdown('**Latest estimated context reduction: '+s.reduction+'**\n\n');
  md.appendText(s.progress);
  md.appendMarkdown('\n\n');
  md.appendText('Original tokens (before ATOF): '+s.before+' tokens\nOptimized tokens (after ATOF): '+s.after+' tokens\nEstimated tokens reduced: '+s.saved+'\nLast 5 hours (retained): '+s.five+'\nLast 24 hours (retained): '+s.day+'\nLast 7 days (retained): '+s.week+'\nLast 30 days (retained): '+s.month);
  md.appendMarkdown('\n\n---\n\n');
  md.appendText(s.note);
  md.appendMarkdown('\n\n[Quick controls](command:atof.showQuickControls) · [Usage](command:atof.showUsage) · [Validation console](command:atof.showValidation)');
  if(enabled!==null)md.appendMarkdown('  ·  [Turn '+(enabled?'OFF':'ON')+'](command:atof.toggleOptimization)');
  return md;
}
async function showUsage(status){
  const s=await readUsage();
  let enabled=null,label='Service unavailable';try{const c=await policy.readControl(api);if(!c.locked)enabled=c.enabled;label=c.label;}catch(_){}
  const items=[
    {label:'Latest estimated reduction: '+s.reduction,description:s.progress},
    {label:'Original tokens (before ATOF)',description:s.before+' tokens'},
    {label:'Optimized tokens (after ATOF)',description:s.after+' tokens'},
    {label:'Estimated tokens reduced',description:s.saved},
    {label:'Last 5 hours (retained)',description:s.five},
    {label:'Last 24 hours (retained)',description:s.day},
    {label:'Last 7 days (retained)',description:s.week},
    {label:'Last 30 days (retained)',description:s.month},
    {label:'Actions',kind:vscode.QuickPickItemKind.Separator},
    {label:'$(output) Open validation console',action:'atof.showValidation'},
    {label:'$(plug) Connect Copilot',action:'atof.connectUniversal'},
    {label:'$(zap) Enable automatic optimization',action:'atof.configureNative'}
  ];
  if(enabled!==null)items.push({label:'$(shield) Turn '+(enabled?'OFF':'ON'),action:'atof.toggleOptimization'});
  const picked=await vscode.window.showQuickPick(items,{title:'ATOF · '+label,placeHolder:s.note});
  if(picked?.action)await vscode.commands.executeCommand(picked.action);
}
let statusEpoch=0,toggling=false;
async function controlStatus(status,onUpdate=()=>{}) {
  const epoch=++statusEpoch;
  try {
    if((await api('/health'))?.status!=='ok')throw Error('Local optimization engine health check failed');
    const raw=await api('/v1/control'),c=policy.state(raw);
    if(epoch!==statusEpoch)return;
    await vscode.commands.executeCommand('setContext','atof.optimizationEnabled',policy.agentState(raw,'copilot').label==='ON');
    if(epoch!==statusEpoch)return;
    status.text=c.label==='ON'||c.label==='OFF'?'$(shield) ATOF '+c.label:'$(warning) ATOF '+c.label.toLowerCase();
    onUpdate(raw);
    noteStatus('ATOF Status: '+c.label+' (local engine connected; '+c.reason+'; live agent delivery separate)');
    status.tooltip=usageTooltip(c.locked?null:c.enabled,{...usageSummary(null),note:c.reason},c.label);
    const usage=await readUsage();if(epoch===statusEpoch)status.tooltip=usageTooltip(c.locked?null:c.enabled,{...usage,note:c.reason+' · '+usage.note},c.label);
  } catch (error) {
    if(epoch!==statusEpoch)return;
    await vscode.commands.executeCommand('setContext','atof.optimizationEnabled',false);
    if(epoch!==statusEpoch)return;
    const reason=runtimeFailure(error);
    status.text=reason.startsWith('Managed runtime is registered but')?'$(warning) ATOF setup required':reason.startsWith('Managed runtime is suspended')?'$(warning) ATOF suspended':'$(debug-disconnect) ATOF offline';
    status.tooltip=usageTooltip(null,{...usageSummary(null),note:reason},'UNAVAILABLE');
    onUpdate(null);
    noteStatus('ATOF Status: UNAVAILABLE ('+reason+')');
  }
}
async function toggle(status,onUpdate=()=>{},expected) {
  if(toggling)return false;
  toggling=true;++statusEpoch;
  try {
    trustedLocal();
    const updated=await policy.changeControl(api,expected);
    await controlStatus(status,onUpdate);
    if(expected===undefined)vscode.window.showInformationMessage('ATOF '+updated.label+' confirmed by local engine. Supported agent paths only.');
    return true;
  } catch (error) {
    const reason=runtimeFailure(error);
    noteStatus('ATOF toggle failed: '+reason);
    await controlStatus(status,onUpdate);
    safeError('Could not change policy. '+reason);
    return false;
  } finally {toggling=false;}
}
async function askAI(syntheticMode=false) {
  try {
    trustedLocal();
    if (!vscode.lm?.selectChatModels || !vscode.LanguageModelChatMessage) return safeError('Language Model API unavailable in this VS Code version.');
    const editor=vscode.window.activeTextEditor;
    const fixture=syntheticMode?validation.synthetic():null;
    const text=fixture?fixture.text:editor&&!editor.selection.isEmpty?editor.document.getText(editor.selection):'';
    const task=fixture?fixture.task:await vscode.window.showInputBox({prompt:'Ask AI with ATOF (single-turn request)',ignoreFocusOut:true});
    if (task===undefined || !task.trim()) return;
    const payload=buildRequest(task,text,budget());
    // Never select another provider silently; selection is user-initiated and may prompt for consent.
    const models=await vscode.lm.selectChatModels({vendor:'copilot'});
    if (!models.length) return safeError('No approved Copilot language model is available.');
    const picked=await vscode.window.showQuickPick(models.map(model=>({label:model.name||model.id,description:model.family,model})),{placeHolder:'Select an approved model'});
    if (!picked) return;
    const permission=await vscode.window.showWarningMessage(
      'Send this task and '+text.length+' selected characters to the local ATOF service, then to '+picked.label+'? Use only authorized content.',{modal:true},'Continue');
    if(permission!=='Continue') return;
    let requestId, preparedResult;
    try {
      const result=await api('/v1/adapters/vscode_copilot_model/prepare','POST',payload,{'X-ATOF-Adapter':'1'});
      acceptPrepared(result,task,text);
      requestId=result.report.request_id;preparedResult=result;
    } catch (_) {
      // Do not silently send raw context if the optimizer is unavailable.
      if(syntheticMode){emitValidation({schema:'atof-console-validation/1',dispatch_status:'not_attempted',reason:'Local preparation unavailable; no model request'},true);return safeError('Synthetic validation requires successful local preparation.');}
      const bypass=await vscode.window.showWarningMessage('ATOF preparation unavailable. Send the original task and selection without optimization?',{modal:true},'Send original');
      if(bypass!=='Send original') return;
      preparedResult=null;requestId=undefined;
    }
    let lastReport;
    const receipt=async outcome=>{if(requestId)try{await api('/v1/integrations/vscode-owned/receipt','POST',{request_id:requestId,outcome},{'X-ATOF-Adapter':'1'});}catch(_){/* advisory only */}};
    const answer=await vscode.window.withProgress({location:vscode.ProgressLocation.Notification,title:'ATOF — waiting for AI response',cancellable:true},async(_,token)=>{
      return validation.dispatch({model:picked.model,makeMessage:value=>vscode.LanguageModelChatMessage.User(value),task,text,result:preparedResult,token,receipt,readPolicy:()=>policy.readAgentControl(api,"copilot"),showSynthetic:syntheticMode,emit:report=>{lastReport=report;emitValidation(report,syntheticMode);}});
    });
    if(answer===null)return;
    const doc=await vscode.workspace.openTextDocument({language:'markdown',content:answer});
    await vscode.window.showTextDocument(doc,{preview:true});
    const measurement=Number.isSafeInteger(lastReport?.sent_message_token_count)?'Selected message difference: '+lastReport.sent_message_tokens_saved+' tokens. ':'Selected model token count unavailable. ';
    vscode.window.showInformationMessage('AI response received. '+measurement+'Not billed usage or whole-chat savings. See ATOF Validation output.');
  } catch (_) { safeError('AI request failed or permission was denied. No automatic retry was attempted.'); }
}
async function askCodexSelected(){
  try{
    trustedLocal();
    const editor=vscode.window.activeTextEditor;
    const evidence=editor&&!editor.selection.isEmpty?editor.document.getText(editor.selection):'';
    if(Array.from(evidence).length>300000)throw Error('Selection exceeds limit');
    const task=await vscode.window.showInputBox({prompt:'Enter a read-only Codex task for the selected text',validateInput:v=>v.trim()&&v.length<=20000?null:'Enter a task up to 20,000 characters'});
    if(!task)return;
    const model=await vscode.window.showInputBox({prompt:'Enter a supported Codex model ID',validateInput:v=>/^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$/.test(v)?null:'Enter a valid model ID'});
    if(!model)return;
    if(await vscode.window.showWarningMessage('Send your task and '+evidence.length+' selected characters to your approved Codex account in a read-only CLI turn? May consume quota. No automatic workspace collection.',{modal:true},'Send to Codex')!=='Send to Codex')return;
    trustedLocal();
    const m=await managed.ensure();if(!m)throw Error('Managed runtime required');
    const args=[...(m.packaged?['agent-dispatch']:['-I','-m','atof.agent_dispatch']),'--agent','codex','--model',model,'--selected','--confirm'];
    const result=await vscode.window.withProgress({location:vscode.ProgressLocation.Notification,title:'ATOF Codex read-only request'},()=>new Promise((resolve,reject)=>{
      const p=require('node:child_process').execFile(m.python,args,{cwd:require('node:os').homedir(),timeout:210000,maxBuffer:4*1024*1024,windowsHide:true},(error,stdout)=>{if(error)return reject(Error('Codex request blocked or failed; no retry'));try{resolve(JSON.parse(stdout))}catch(_){reject(Error('Invalid host response'))}});
      p.stdin.on('error',()=>{});p.stdin.end(Buffer.from(JSON.stringify({task,evidence}),'utf8'));
    }));
    emitValidation(result.report||{status:result.status,provider_savings_verified:false},true);
    if(result.status!=='host_response_returned'||typeof result.answer!=='string')throw Error('Submission unconfirmed');
    const doc=await vscode.workspace.openTextDocument({language:'plaintext',content:result.answer});
    await vscode.window.showTextDocument(doc,{preview:true});
  }catch(e){safeError(String(e.message||e))}
}
async function validateAgentDispatch(){
  try{
    trustedLocal();
    const agent=await vscode.window.showQuickPick(['codex','claude'],{title:'Synthetic CLI validation'});
    if(!agent)return;
    const model=await vscode.window.showInputBox({prompt:'Enter the explicit model ID supported by your installed CLI',validateInput:v=>/^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$/.test(v)?null:'Enter a valid model ID'});
    if(!model)return;
    const order=await vscode.window.showQuickPick(['AB','BA'],{title:'AB = OFF then ON; BA = ON then OFF'});
    if(!order)return;
    const consent=await vscode.window.showWarningMessage('Run two synthetic model requests through your existing approved CLI account? This may consume quota. No project input is supplied; host policies remain in effect.',{modal:true},'Run two requests');
    if(consent!=='Run two requests')return;
    trustedLocal();
    const m=await managed.ensure();
    if(!m)throw Error('Managed runtime required');
    const args=[...(m.packaged?['agent-dispatch']:['-I','-m','atof.agent_dispatch']),'--agent',agent,'--model',model,'--order',order,'--confirm'];
    const exec=require('node:util').promisify(require('node:child_process').execFile);
    const result=await vscode.window.withProgress({location:vscode.ProgressLocation.Notification,title:'ATOF synthetic CLI comparison'},()=>exec(m.python,args,{cwd:require('node:os').homedir(),timeout:390000,maxBuffer:65536,windowsHide:true}));
    emitValidation(JSON.parse(result.stdout),true);
  }catch(_){safeError('CLI validation blocked or failed. Check approved native CLI, model ID, runtime, and selected agent ON state. No automatic retry.');}
}
async function validateLocal(){
  try{
    trustedLocal();
    const {task,text}=validation.synthetic();
    const result=await api('/v1/adapters/vscode_copilot_model/prepare','POST',buildRequest(task,text,budget()),{'X-ATOF-Adapter':'1'});
    const prepared=validation.canonicalPrepared(result,task,text);
    emitValidation(validation.makeReport({task,text,prepared,result,showSynthetic:true}),true);
  }catch(_){safeError('Local synthetic validation unavailable. No model request was made.');}
}
async function optimizeSelection(){
  try {
    trustedLocal();
    const editor=vscode.window.activeTextEditor;
    if(!editor||editor.selection.isEmpty) return vscode.window.showInformationMessage('Select text first.');
    const content=editor.document.getText(editor.selection);
    const task=await vscode.window.showInputBox({prompt:'Task for local candidate only',value:'Explain the selected content'});
    if(!task) return;
    const ok=await vscode.window.showWarningMessage('Send selected text to local ATOF only?',{modal:true},'Optimize');
    if(ok!=='Optimize') return;
    const r=await api('/v1/optimize','POST',buildRequest(task,content,budget()));
    const doc=await vscode.workspace.openTextDocument({language:'plaintext',content:r.optimized_context||content});
    await vscode.window.showTextDocument(doc,{preview:true});
  } catch (_) { safeError('Local candidate unavailable. Original editor content was not changed.'); }
}
async function cloudSelection(ctx){
  try{
    trustedLocal();
    const cloud=require('./cloud-client');
    const editor=vscode.window.activeTextEditor;
    if(!editor||editor.selection.isEmpty)return safeError('Select authorized evidence first.');
    const context=editor.document.getText(editor.selection);
    const configured=config().get('cloudUrl','');
    const url=cloud.origin(configured||await vscode.window.showInputBox({prompt:'Approved ATOF cloud HTTPS origin'}));
    let credential=await ctx.secrets.get('atof.cloud.'+url);
    if(!credential){
      credential=await vscode.window.showInputBox({prompt:'Private ATOF cloud pilot credential',password:true,ignoreFocusOut:true});
      if(!/^[A-Za-z0-9_-]{43}$/.test(credential||''))return;
      await ctx.secrets.store('atof.cloud.'+url,credential);
    }
    const task=await vscode.window.showInputBox({prompt:'Task for cloud candidate',value:'Analyze the selected evidence'});if(!task)return;
    const kind=await vscode.window.showQuickPick(['context','error_output','test_output','diff','tool_output'],{placeHolder:'Evidence type'});if(!kind)return;
    const ok=await vscode.window.showWarningMessage('Send the selected text and task to '+url+'? Only approved non-sensitive evidence. This does not submit to Copilot.',{modal:true},'Send authorized evidence');
    if(ok!=='Send authorized evidence')return;
    const r=await cloud.optimize(url,credential,{task,context,context_type:kind,ide:'vscode',authorized:true,optimization_enabled:true});
    const doc=await vscode.workspace.openTextDocument({language:'plaintext',content:r.optimized_context||context});
    await vscode.window.showTextDocument(doc,{preview:true});
    vscode.window.showInformationMessage('ATOF cloud candidate: '+r.original_estimated_tokens+' → '+r.optimized_estimated_tokens+' estimated tokens; '+r.executed_features.join(', ')+'; not sent to AI.');
  }catch(_){safeError('Cloud candidate unavailable. Check approved HTTPS origin and credential; original was not changed.');}
}
function activate(ctx) {
  require('./update-notifier').activate(vscode, ctx);
  const status=vscode.window.createStatusBarItem('atof.globalStatus',vscode.StatusBarAlignment.Right,89);
  status.name='ATOF ON/OFF';status.command='atof.showUsage';status.text='$(sync) ATOF checking';status.show();
  const agentBar=vscode.window.createStatusBarItem('atof.selectedAgent',vscode.StatusBarAlignment.Right,90);
  agentBar.name='ATOF selected agent';agentBar.command='atof.selectAgent';agentBar.show();
  let selected=quick.selectedAgent(ctx.workspaceState.get('atof.selectedAgent')),quickControl=null;
  const quickProvider=createWebviewProvider(vscode,()=>({control:quickControl,agent:selected}),{
    select:setSelectedAgent,
    toggle:async expected=>{const ok=await toggle(status,renderQuick,expected);refreshCenter();return ok;},
    toggleAgent:toggleCurrentAgent
  });
  ctx.subscriptions.push(status,agentBar,quickProvider,
    vscode.window.registerWebviewViewProvider('atof.controlCenter',quickProvider.left),
    vscode.window.registerWebviewViewProvider('atof.quickControls',quickProvider.right));
  function renderQuick(raw){
    quickControl=raw;
    const model=quick.describe(raw,selected);
    agentBar.text=model.agentStatus;agentBar.tooltip=model.agentTooltip;
    quickProvider.refresh();
  }
  const refreshStatus=()=>controlStatus(status,renderQuick);
  renderQuick(null);
  async function selectAgent(){
    const choice=await vscode.window.showQuickPick(Object.entries(quick.AGENTS).map(([id,name])=>({
      id,label:name,description:(id===selected?'Selected · ':'')+quick.describe(quickControl,id).scoped.label})),
      {title:'ATOF: Switch AI agent',placeHolder:'Select the agent you want to control'});
    if(!choice||!Object.hasOwn(quick.AGENTS,choice.id))return false;
    return setSelectedAgent(choice.id);
  }
  async function setSelectedAgent(id){
    if(typeof id!=='string'||!Object.hasOwn(quick.AGENTS,id))return false;
    await ctx.workspaceState.update('atof.selectedAgent',id);
    selected=id;renderQuick(quickControl);
    refreshCenter();return true;
  }
  async function toggleCurrentAgent(target=selected,expected){
    if(toggling||target!==selected)return false;
    toggling=true;++statusEpoch;
    try{
      trustedLocal();
      const result=await policy.changeAgentControl(api,target,expected);
      noteStatus('ATOF '+quick.AGENTS[target]+' '+result.label+' · policy readback confirmed');return true;
    }catch(e){safeError(String(e.message||e));return false;}
    finally{await refreshStatus();refreshCenter();toggling=false;}
  }
  async function connectSelectedAgent(){
    const commands={copilot:'atof.connectUniversal',codex:'atof.connectCodex',claude:'atof.connectClaudeCode'};
    await vscode.commands.executeCommand(commands[selected]);
  }
  const output=vscode.window.createOutputChannel('ATOF Native Integration');ctx.subscriptions.push(output);
  validationOutput=vscode.window.createOutputChannel('ATOF Validation');ctx.subscriptions.push(validationOutput);
  let verificationLabel='Not run';
  const centerProvider=createProvider(vscode,async()=>{
    let m=null,runtime;
    try{m=managed.discover();runtime=m?{installed:true,port:m.port,suspended:!m.autostart}:{installed:false};}
    catch(error){runtime={installed:true,state:error.state||'corrupted',reason:String(error.message||'ATOF runtime discovery failed').slice(0,180)};}
    let control=null,latest=null,agents=null,agentCapabilities=null,copilot={installed:universal.copilotDetected(),registered:false,discovered:false,unavailable:false,toolAvailable:Boolean(vscode.lm?.registerTool)};
    if(m?.state==='incomplete')runtime={installed:true,state:'incomplete',reason:'Registered runtime is missing its executable · choose ATOF: Start or Resume Runtime to repair'};
    else if(m&&m.autostart&&vscode.workspace.isTrusted&&!vscode.env.remoteName){
      try{
        await managed.ensure();
        const status=await request(m.origin,'/v1/runtime/status');
        runtime={...runtime,connected:true,port:status.port,version:status.version};
      }catch(error){runtime.reason=String(error.message||'runtime unavailable').slice(0,160);}
    }else if(!m){
      try{await request(origin(),'/health');runtime={installed:false,connected:true,reason:'legacy local service connected'};}catch(_){}
    }
    if(vscode.workspace.isTrusted&&!vscode.env.remoteName){
      try{control=await api('/v1/control');}catch(_){}
      try{const state=await api('/v1/dashboard/state');latest=state.latest||null;}catch(_){}
      try{agents=await api('/v1/universal/status');}catch(_){}
      try{agentCapabilities=await api('/v1/agents/capabilities');}catch(_){}
      const id=ctx.workspaceState.get(universal.KEY);
      if(id){
        try{const state=await api('/v1/universal/status');copilot.registered=state.clients.some(client=>client.id===id);copilot.discovered=state.activity.some(event=>event.client_id===id&&event.event==='tools_list');}catch(_){copilot.unavailable=true;}
      }
      if(roots().length===1){
        try{const target=nativeTarget();if(target)copilot.hooksConfigured=await native.exact(fs.realpathSync(roots()[0]),target.python,target.script,target.origin,target.managed,target.packaged)==='configured';}
        catch(_){copilot.unavailable=true;}
      }
    }
    return {version:require('./package.json').version,runtime,control,latest,copilot,agents,agentCapabilities,verification:verificationLabel,selectedAgent:selected};
  });
  const centerView=vscode.window.createTreeView('atof.advancedControls',{treeDataProvider:centerProvider,showCollapseAll:false});
  ctx.subscriptions.push(centerView);
  const refreshCenter=()=>centerProvider.refresh();
  const offerRuntimeProvision=async installed=>{
    const runtimeDir=path.join(ctx.extensionPath,'runtime');
    if(!installed&&fs.existsSync(path.join(runtimeDir,'windows-embedded-x64','embedded-manifest.json')))return require('./embedded-python').setup({runtimeDir,confirm:async()=>await vscode.window.showInformationMessage('Initialize the separately approved embedded Python runtime? No system Python is required.','Initialize ATOF')==='Initialize ATOF'});
    return managed.provision({bundle:path.join(ctx.extensionPath,'runtime','windows-x64'),confirm:async()=>{
    const action=installed?'Repair and Start':'Install and Start';
    return await vscode.window.showInformationMessage(installed?'ATOF registration exists, but its runtime executable is missing. Repair it from the approved bundled runtime?':'ATOF runtime is not installed. Install the organization-approved shared runtime under your local Windows profile and start it now?',action)===action;
  }});};
  if(vscode.workspace.isTrusted&&!vscode.env.remoteName){
    try{
      const installed=managed.discover();
      if(installed?.state==='incomplete')offerRuntimeProvision(true).then(()=>{void refreshStatus();refreshCenter()}).catch(error=>{status.text='$(shield) ATOF · repair blocked';output.appendLine('Runtime repair blocked: '+String(error.message||error));refreshCenter()});
      else if(installed?.autostart)managed.ensure().then(()=>{void refreshStatus();refreshCenter()}).catch(error=>{status.text='$(shield) ATOF · disconnected';output.appendLine('Managed runtime startup deferred: '+String(error.message||'unavailable'));refreshCenter()});
      else if(installed)status.text='$(shield) ATOF · suspended';
      else if(!installed)offerRuntimeProvision(false).then(()=>{refreshCenter();void refreshStatus();}).catch(error=>{status.text='$(shield) ATOF · runtime blocked';output.appendLine('Runtime provisioning blocked: '+String(error.message||error));refreshCenter();});
    }catch(error){output.appendLine('Managed runtime discovery failed: '+String(error.message||'invalid installation'));}
  }
  vscode.commands.executeCommand('setContext','atof.universalConfigured',Boolean(ctx.workspaceState.get(universal.KEY)));
  const roots=()=> (vscode.workspace.workspaceFolders||[]).filter(f=>f.uri.scheme==='file').map(f=>f.uri.fsPath);
  async function notify(before,after,ids,requestId,source,clientId='',agent='Copilot'){
    if(!Number.isSafeInteger(before)||!Number.isSafeInteger(after)||after>=before)return;
    if(!await claimNotification(ctx,requestId,source,clientId))return;
    const saved=before-after;
    emitValidation({schema:'atof-console-validation/1',atof_status:'UNVERIFIED_AT_DISPATCH',agent,request_id:requestId,source,original_token_count:null,optimized_token_count:null,sent_message_tokens_saved:null,original_engine_estimate:before,optimized_engine_estimate:after,estimated_context_reduction:saved,executed_features:ids,features_applied_to_confirmed_dispatch:[],dispatch_status:'candidate_observed',optimized_prompt_sent_to_model_api:false,model_consumption_independently_verified:false,provider_savings_verified:false,note:'Native tool or hook candidate only. Original prompt and actual provider counts unavailable.'});
    if(!config().get('notificationsEnabled',true))return;
    vscode.window.showInformationMessage('ATOF · '+agent+' optimization candidate prepared: '+before+' → '+after+' estimated tokens ('+saved+' estimated removed); '+ids.join(', ')+'. Model use and billed savings unverified.','View Console').then(action=>{if(action==='View Console')validationOutput?.show(true)});
  }
  function nativeTarget(){
    const m=managed.discover();
    if(m&&process.platform==='win32'){
      if(m.packaged)return {python:m.python,script:null,origin:m.origin,managed:true,packaged:true};
      const script=path.join(path.dirname(m.python),'..','Lib','site-packages','atof','native_hook.py');
      if(!fs.existsSync(script))throw Error('Install the current managed ATOF runtime first.');
      return {python:m.python,script,origin:m.origin,managed:true,packaged:false};
    }
    return null;
  }
  async function onboard(){
    try{
      trustedLocal();if(!universal.copilotDetected())return safeError('GitHub Copilot is not installed.');
      const folders=roots();if(folders.length!==1)return safeError('Open one trusted local workspace.');
      const root=fs.realpathSync(folders[0]);
      let target=nativeTarget();
      if(target){await managed.ensure();}
      else{
        const picked=await vscode.window.showOpenDialog({canSelectFiles:true,canSelectMany:false,canSelectFolders:false,openLabel:'Select approved Python executable (ATOF virtual environment)'});
        if(!picked?.length||picked[0].scheme!=='file')return;
        target={python:picked[0].fsPath,script:path.join(ctx.extensionPath,'native-hook.py'),origin:origin(),managed:false};
      }
      if(!(target.packaged?path.basename(target.python).toLowerCase()==='atof-runtime.exe':/^python(?:3(?:\.\d+)?)?(?:\.exe)?$/i.test(path.basename(target.python))))return safeError('Select an approved ATOF runtime executable.');
      const args=[root,target.python,target.script,target.origin,target.managed,target.packaged];
      const state=await native.exact(...args);
      if(state==='configured'){vscode.window.showInformationMessage('ATOF native hooks already configured. Start a new Copilot harness session.');return true;}
      if(state==='conflict')throw Error('Existing ATOF hook differs. Review/remove the old ATOF file manually; no overwrite.');
      const consent=await vscode.window.showWarningMessage('Enable automatic ATOF optimization for normal Copilot Agent sessions in this project? Six workspace lifecycle hooks will send eligible prompt/tool evidence to the local service. Review organization policy. The generated .github/hooks/atof-native-local.json is machine-specific; do not commit it. This does not change Copilot permissions or sign-in.',{modal:true},'Enable automatic optimization');
      if(consent!=='Enable automatic optimization')return false;
      trustedLocal();
      if(roots().length!==1||fs.realpathSync(roots()[0])!==root)return false;
      const installed=await native.install(...args);
      output.appendLine('Workspace hook configuration created: '+installed);
      vscode.window.showInformationMessage('ATOF native hooks configured. Select the Copilot harness and start a new Agent session. Hook execution and model consumption are not yet verified.');
      return true;
    }catch(e){output.appendLine('Native onboarding failed: '+e.message);safeError('Native onboarding incomplete; see ATOF Native Integration output.');return false}
  }
  async function removeNative(){
    try{
      trustedLocal();if(roots().length!==1)return;
      const t=nativeTarget();if(!t)return safeError('Remove the legacy hook manually after review.');
      const root=fs.realpathSync(roots()[0]);
      if(await vscode.window.showWarningMessage('Remove only the exact ATOF workspace hook configuration?',{modal:true},'Remove hooks')!=='Remove hooks')return;
      trustedLocal();await native.remove(root,t.python,t.script,t.origin,t.managed,t.packaged);
      vscode.window.showInformationMessage('ATOF workspace hooks removed. Start a new Copilot session.');
    }catch(_){safeError('Hook differs or cannot be removed safely. Review it manually.')}
  }
  async function diagnostic(){
    const folders=roots();
    let installed='single_workspace_required';try{const t=nativeTarget();if(folders.length===1)installed=t?await native.exact(fs.realpathSync(folders[0]),t.python,t.script,t.origin,t.managed,t.packaged):await native.inspect(folders[0],path.join(ctx.extensionPath,'native-hook.py'));}catch(_){installed='runtime_unavailable'}
    let reachable=false,observed=false;
    try{const state=await api('/v1/control');reachable=state.available;const h=await api('/v1/analytics/history?limit=200');if(folders.length===1){const key=native.workspaceRef(fs.realpathSync(folders[0]));observed=h.records.some(r=>r.native_workspace_ref===key)}}catch(_){}
    const line='ATOF native: local service '+(reachable?'reachable':'unavailable')+'; trusted '+vscode.workspace.isTrusted+'; hook file '+installed+'; hook activity '+(observed?'recorded':'not observed')+'; tool API '+Boolean(vscode.lm?.registerTool);
    output.appendLine(line);output.show(true);vscode.window.showInformationMessage(line);
  }
  let seeded=false,seen=new Set(),polling=false;
  async function nativePoll(){
    if(polling)return;polling=true;
    try{if(!vscode.workspace.isTrusted||vscode.env.remoteName||roots().length!==1)return;
      const key=native.workspaceRef(fs.realpathSync(roots()[0]));
      const data=await api('/v1/analytics/history?limit=200');
      if(!data.enabled)return;
      const records=data.records.filter(r=>r.native_workspace_ref===key);
      if(seeded)for(const r of records.slice().reverse())if(!seen.has(r.request_id)){
        output.appendLine('Native '+r.native_event+': '+r.native_reason+' ('+r.request_id+')');
        if(['replacement_prepared','transformed_prompt_replacement_prepared'].includes(r.native_reason))void notify(r.before_estimate,r.after_estimate,r.features.map(f=>f.id),r.request_id,'native',key);
      }
      seen=new Set(records.map(r=>r.request_id));seeded=true;
    }catch(_){}finally{polling=false}
  }
  const pollTimer=setInterval(nativePoll,4000);ctx.subscriptions.push({dispose:()=>clearInterval(pollTimer)});nativePoll();
  if(vscode.workspace.isTrusted&&!vscode.env.remoteName&&roots().length===1&&universal.copilotDetected()){
    const key='atof.universalOnboardingV3Offered';
    universal.restore(ctx).then(async data=>{
      if(data?.state==='registered'||data?.state==='conflict'||ctx.workspaceState.get(universal.KEY)||ctx.workspaceState.get(key))return;
      await ctx.workspaceState.update(key,true);
      const choice=await vscode.window.showInformationMessage('ATOF: enable Copilot optimization for this project. One-time file approval; no ATOF login.','Connect','Later');
      if(choice==='Connect')await connectUniversal();
    }).catch(()=>{output.appendLine('ATOF onboarding discovery unavailable; check managed runtime or use Connect Copilot.')});
  }
  if(vscode.workspace.isTrusted&&!vscode.env.remoteName&&roots().length===1&&universal.copilotDetected()){
    (async()=>{
      const t=nativeTarget();if(!t)return;
      const root=fs.realpathSync(roots()[0]),key='atof.nativePhase4Offered';
      if(await native.exact(root,t.python,t.script,t.origin,t.managed,t.packaged)!=='missing'||ctx.workspaceState.get(key))return;
      await ctx.workspaceState.update(key,true);
      const choice=await vscode.window.showInformationMessage('ATOF: enable automatic Copilot hook optimization for this project?','Enable','Later');
      if(choice==='Enable')await onboard();
    })().catch(()=>{output.appendLine('ATOF automatic hook setup unavailable; check managed runtime.')});
  }
  if(vscode.lm?.registerTool && vscode.LanguageModelToolResult && vscode.LanguageModelTextPart){
    ctx.subscriptions.push(vscode.lm.registerTool(TOOL_NAME,{
      prepareInvocation(options){return {invocationMessage:'ATOF: read and optimize source',confirmationMessages:{title:'Allow ATOF source retrieval?',message:'Read authorized source in this trusted workspace, send it to local ATOF and return evidence to Copilot: '+String(options.input?.paths?.join(', ')||options.input?.path||'')}};},
      async invoke(options,token){
        const result=await readContext({input:options.input,token,api,budget:budget(),trusted:()=>vscode.workspace.isTrusted&&!vscode.env.remoteName,roots,onOutcome:({accepted,report})=>{output.appendLine('Native source tool: '+(accepted?'candidate accepted':'no candidate')+' ('+report.request_id+')');if(accepted)void notify(report.original_estimated_tokens,report.optimized_estimated_tokens,report.executed_features,report.request_id,'source-tool')}});
        return new vscode.LanguageModelToolResult([new vscode.LanguageModelTextPart(result)]);
      }
    }));
  }
  let refreshing=false;
  const refresh=async()=>{if(refreshing||toggling)return;refreshing=true;try{await refreshStatus()}finally{refreshing=false}};
  const timer=setInterval(refresh,10000);ctx.subscriptions.push({dispose:()=>clearInterval(timer)});refresh();
  const centerTimer=setInterval(refreshCenter,10000);ctx.subscriptions.push({dispose:()=>clearInterval(centerTimer)});refreshCenter();
  const event=new vscode.EventEmitter();ctx.subscriptions.push(event);
  const KEY='atof.approvedMcpPython';
  function approvedPython() {
    if(!vscode.workspace.isTrusted||vscode.env.remoteName) return undefined;
    const value=ctx.globalState.get(KEY);
    if(typeof value!=='string'||!path.isAbsolute(value)) return undefined;
    try {return fs.statSync(value).isFile()?value:undefined;}catch(_){return undefined;}
  }
  if(vscode.lm?.registerMcpServerDefinitionProvider&&vscode.McpStdioServerDefinition){
    ctx.subscriptions.push(vscode.lm.registerMcpServerDefinitionProvider('atof.localMcp',{
      onDidChangeMcpServerDefinitions:event.event,
      provideMcpServerDefinitions:()=>{
        const python=approvedPython();if(!python)return [];
        const server=new vscode.McpStdioServerDefinition('ATOF Copilot (explicit tool)',python,
          ['-I','-m','atof.mcp_server','--agent','copilot'],
          {'ATOF_ANALYTICS_ENABLED':'1','ATOF_MCP_SMOKE_TEST':null},'0.8.0');
        server.cwd=vscode.Uri.file(path.dirname(python));return [server];
      },
      resolveMcpServerDefinition:server=>approvedPython()===server.command?server:undefined
    }));
  }
  async function configureCopilot(){
    try{
      trustedLocal();
      if(!vscode.lm?.registerMcpServerDefinitionProvider||!vscode.McpStdioServerDefinition) return safeError('This VS Code version does not support extension MCP definitions.');
      const selected=await vscode.window.showOpenDialog({canSelectMany:false,canSelectFiles:true,canSelectFolders:false,openLabel:'Select approved ATOF virtual environment Python'});
      if(!selected?.length||selected[0].scheme!=='file') return;
      const python=selected[0].fsPath;
      if(!path.isAbsolute(python)||!/^python(?:3(?:\.\d+)?)?(?:\.exe)?$/i.test(path.basename(python))||!fs.statSync(python).isFile()) return safeError('Select the Python executable from the installed ATOF virtual environment.');
      const confirmed=await vscode.window.showWarningMessage('Register this local ATOF Python executable for optional Copilot MCP? Do not add it if an ATOF MCP server is already configured. VS Code and organization approvals still apply.\n'+python,{modal:true},'Register');
      if(confirmed!=='Register')return;
      await ctx.globalState.update(KEY,python);event.fire();
      vscode.window.showInformationMessage('ATOF MCP definition registered. Start/approve it in MCP: List Servers. Registration is not proof of a live connection.');
    }catch(_){safeError('MCP registration was not completed.');}
  }
  async function disableCopilot(){
    await ctx.globalState.update(KEY,undefined);event.fire();
    vscode.window.showInformationMessage('Extension-provided MCP definition removed. Stop an existing running MCP server through VS Code if needed.');
  }
  async function connectUniversal(){try{const data=await universal.setup(ctx);if(data){output.appendLine('Universal registration: '+data.client_id);await refreshStatus()}}catch(e){safeError(e.message||'Universal setup failed.')}}
  async function connectAgent(surfaces){
    const surface=await vscode.window.showQuickPick(surfaces,{title:'Select local MCP client surface'});if(!surface)return;
    try{const data=await universal.connectAgent(ctx,surface);if(data){output.appendLine('Agent registration: '+data.agent+' / '+data.surface+' / '+data.client_id);refreshCenter();}}
    catch(e){safeError(e.message||'Agent setup failed.');}
  }
  async function disconnectAgent(){
    const surface=await vscode.window.showQuickPick(['codex_cli','codex_ide','claude_code_cli','claude_code_ide'],{title:'Select the ATOF registration to disconnect'});if(!surface)return;
    try{const data=await universal.disconnectAgent(ctx,surface);if(data){output.appendLine('Disconnected '+data.agent+' / '+data.surface);vscode.window.showInformationMessage(data.agent+' disconnected; other agents and MCP servers were retained.');refreshCenter();}}
    catch(e){safeError(e.message||'Agent disconnect failed.');}
  }
  async function universalDiagnostics(){try{const s=await api('/v1/universal/status');const id=ctx.workspaceState.get(universal.KEY);const registered=s.clients.some(c=>c.id===id);const recent=s.activity.filter(a=>a.client_id===id);const line='ATOF Universal: '+(registered?'registered':'not registered')+'; '+(recent.some(a=>a.event==='tools_list')?'tools discovered':'discovery not observed')+'; '+(recent[0]?.event||'no activity');output.appendLine(line);output.show(true);vscode.window.showInformationMessage(line)}catch(_){safeError('Start the universal backend and check the configured port.')}}
  async function verifyATOF(){
    try{
      trustedLocal();
      await api('/health');
      const report=await api('/v1/verification/quick','POST',{}, {'X-ATOF-Control':'1'});
      if(report.schema!=='atof-phase13/1')throw Error('Packaged verification returned an unknown report.');
      verificationLabel=report.status||'NOT_TESTED';refreshCenter();
      let copilotStatus=universal.copilotDetected()?'not connected':'extension unavailable';
      const clientId=ctx.workspaceState.get(universal.KEY);
      if(clientId){
        try{
          const connection=await api('/v1/universal/status');
          const registered=connection.clients.some(client=>client.id===clientId);
          const discovered=connection.activity.some(event=>event.client_id===clientId&&event.event==='tools_list');
          copilotStatus=registered?(discovered?'registered; tool discovery observed':'registered; discovery not observed'):'registration unavailable';
        }catch(_){copilotStatus='connection status unavailable';}
      }else if(vscode.workspace.workspaceFolders?.length===1){
        try{
          const target=nativeTarget();
          if(target&&await native.exact(fs.realpathSync(vscode.workspace.workspaceFolders[0].uri.fsPath),
            target.python,target.script,target.origin,target.managed,target.packaged)==='configured')
            copilotStatus='native hooks configured; host execution unverified';
        }catch(_){copilotStatus='connection status unavailable';}
      }
      const features=report.features||{};
      const levels=report.levels||{};
      let agentStatus='agent status unavailable';
      try {
        const connection=await api('/v1/universal/status');
        agentStatus=['copilot','codex','claude'].map(agent=>{
          const clients=connection.clients.filter(client=>client.agent===agent);
          const ids=new Set(clients.map(client=>client.id));
          const events=connection.activity.filter(event=>ids.has(event.client_id));
          return agent+': '+(clients.length?(events.some(event=>event.event==='tools_list')?'discovery observed':'registered; discovery not observed'):'not registered')+
            (events.some(event=>event.event==='tools_call')?'; invocation observed':'')+
            (events.some(event=>event.event==='candidate_returned')?'; candidate prepared':'')+
            (events.some(event=>event.event==='adapter_output_emitted')?'; adapter output emitted':'');
        }).join(' · ');
      } catch(_) {}
      const message='ATOF verification '+verificationLabel+' · features '+String(features.passed??'?')+'/'+String(report.total_features??'?')+
        ' · detection '+String(report.detection?.passed??'?')+'/'+String(report.detection?.total??'?')+
        ' · Copilot '+copilotStatus+' · '+agentStatus+' · model consumption '+String(levels['3']||'NOT_VERIFIED_LIVE')+' · provider usage '+String(levels['4']||'NOT_VERIFIED_PROVIDER');
      const choice=await vscode.window.showInformationMessage(message,'View Diagnostics');
      if(choice==='View Diagnostics')await diagnostics();
    }catch(error){
      verificationLabel='BLOCKED';refreshCenter();
      vscode.window.showWarningMessage('ATOF verification blocked. Check the managed runtime and open Diagnostics for details.');
      output.appendLine('Verification blocked: '+String(error.message||'local verification unavailable'));
    }
  }
  async function diagnostics(){
    try{
      const m=managed.discover();
      const lines=['ATOF VS Code '+require('./package.json').version,'Workspace trusted: '+Boolean(vscode.workspace.isTrusted),
        'Local window: '+!Boolean(vscode.env.remoteName),'Managed runtime: '+(m?'installed':'not discovered'),
        'Runtime suspension: '+(m&&!m.autostart?'explicitly suspended':'not suspended')];
      if(m){try{const state=await request(m.origin,'/v1/runtime/status');lines.push('Runtime: connected · '+state.version+' · port '+state.port);}catch(error){lines.push('Runtime: unavailable · '+String(error.message||'check installation').slice(0,180));}}
      try{const c=await api('/v1/control');lines.push('Effective optimization policy: '+(c.available?(c.settings.enabled?'ON':'OFF'):'unavailable'));}catch(_){lines.push('Effective optimization policy: unavailable');}
      try{const state=await api('/v1/dashboard/state');lines.push('Latest delivery: '+(state.latest?.delivery_label||'none'));lines.push('Latest fidelity: '+(state.latest?.fidelity_status||'unavailable'));lines.push('Model consumption verified: '+Boolean(state.latest?.model_consumption_verified));lines.push('Provider savings verified: '+Boolean(state.provider_savings_verified));}catch(_){lines.push('Analytics: unavailable');}
      output.appendLine(lines.join('\n'));output.show(true);vscode.window.showInformationMessage('ATOF diagnostics opened in the Output panel.');
    }catch(error){output.appendLine('ATOF diagnostics: '+String(error.message||'unavailable'));output.show(true);}
  }
  async function disconnectCopilot(){
    const choice=await vscode.window.showQuickPick([
      {label:'Disconnect Copilot MCP for this project',description:'Remove the exact ATOF entry and revoke its local authorization',id:'mcp'},
      {label:'Remove ATOF workspace hooks',description:'Remove only the exact ATOF-owned hook file',id:'hooks'},
      {label:'Remove extension-provided MCP',description:'Stop contributing the optional extension MCP server',id:'extension'}
    ],{title:'Disconnect an ATOF Copilot integration'});
    if(!choice)return;
    try{
      if(choice.id==='mcp'){
        const result=await universal.disconnect(ctx);
        if(result?.removed)vscode.window.showInformationMessage('ATOF Copilot MCP disconnected; other Copilot settings were preserved.');
        else if(result)vscode.window.showInformationMessage('No ATOF Copilot MCP registration was found.');
      }else if(choice.id==='hooks')await removeNative();
      else await disableCopilot();
      refreshCenter();
    }catch(error){safeError(String(error.message||'Disconnect was not completed.'));}
  }
  let universalSeen=null,universalPolling=false;
  const universalPoll=async()=>{
    if(universalPolling||!vscode.workspace.isTrusted||vscode.env.remoteName)return;
    universalPolling=true;
    try{
      const s=await api('/v1/universal/status');
      const clients=new Map(s.clients.map(client=>[client.id,client]));
      const recent=s.activity.filter(event=>event.client_id&&event.request_id&&clients.has(event.client_id));
      if(universalSeen!==null)for(const event of recent.slice().reverse()){
        const client=clients.get(event.client_id);
        if(universalSeen.has(event.request_id))continue;
        output.appendLine((client.agent||'Agent')+' '+event.event+': '+event.reason+' ('+event.request_id+')');
        if(event.event==='candidate_returned')void notify(event.before_estimate,event.after_estimate,event.features||[],event.request_id,'universal',client.id,client.agent||'Agent');
      }
      universalSeen=new Set(recent.map(event=>event.request_id));
    }catch(_){}finally{universalPolling=false}
  };
  const ut=setInterval(universalPoll,4000);ctx.subscriptions.push({dispose:()=>clearInterval(ut)});universalPoll();
  const provisionRuntime=async()=>{try{trustedLocal();const runtime=await managed.provision({bundle:path.join(ctx.extensionPath,'runtime','windows-x64'),confirm:async()=>await vscode.window.showInformationMessage('Install or safely update the organization-approved ATOF runtime and start it?','Continue')==='Continue'});if(!runtime)throw Error('Provisioning cancelled');if(runtime.autostart){await managed.ensure();status.text='$(shield) ATOF · connected';await refreshStatus()}else status.text='$(shield) ATOF · suspended';refreshCenter()}catch(error){safeError('ATOF runtime provisioning failed: '+String(error.message||'check publisher approval, package integrity and runtime diagnostics'));}};
  const repairLegacyRuntime=async()=>{try{trustedLocal();const runtime=await require('./approved-python').setup({bundle:path.join(ctx.extensionPath,'runtime','windows-python-x64'),repairLegacy:true,confirm:async()=>await vscode.window.showWarningMessage('Repair the exact legacy Python registration using the separately approved bundled wheels? The old environment and duplicate manifest will be backed up. Close other IDE windows and agent sessions first. No policy settings will change.',{modal:true},'Repair approved runtime')==='Repair approved runtime'});if(runtime){await refreshStatus();refreshCenter();vscode.window.showInformationMessage(runtime.autostart?'ATOF repaired and connected.':'ATOF repaired; explicitly resume the suspended runtime when ready.');return true;}return false;}catch(error){safeError('Approved legacy repair blocked or failed. '+String(error.message||error).slice(0,350)+' · Keep both runtime folders intact. Use the separately authorized Core Windows maintenance procedure if that is your approved deployment mode.');refreshCenter();return false;}};
  const setupApprovedPython=async()=>{try{trustedLocal();const runtime=await require('./approved-python').setup({bundle:path.join(ctx.extensionPath,'runtime','windows-python-x64'),confirm:async()=>await vscode.window.showWarningMessage('Set up the separately approved CPython 3.11 runtime using the offline ATOF wheel bundle? This is not a fallback from an executable denial.','Set Up Python')==='Set Up Python'});if(runtime){await refreshStatus();refreshCenter();vscode.window.showInformationMessage(runtime.autostart?'ATOF approved Python runtime connected.':'ATOF Python runtime registered; explicitly resume when ready.')}}catch(error){safeError(String(error.message||error));refreshCenter()}};
  const commands={'atof.repairLegacyRuntime':repairLegacyRuntime,'atof.selectAgent':selectAgent,'atof.toggleCurrentAgent':toggleCurrentAgent,'atof.connectSelectedAgent':connectSelectedAgent,'atof.showQuickControls':()=>vscode.commands.executeCommand('atof.quickControls.focus'),'atof.toggleAgentOptimization':async()=>{if(await selectAgent())await toggleCurrentAgent()},'atof.setupEmbeddedPython':async()=>{try{trustedLocal();const r=await require('./embedded-python').setup({runtimeDir:path.join(ctx.extensionPath,'runtime'),confirm:async()=>await vscode.window.showWarningMessage('Initialize the approved embedded runtime? Existing installations will not be replaced.','Initialize ATOF')==='Initialize ATOF'});if(r){await refreshStatus();refreshCenter();}}catch(e){safeError(String(e.message||e));refreshCenter()}},'atof.setupApprovedPython':setupApprovedPython,'atof.startRuntime':async()=>{try{trustedLocal();let runtime=managed.discover();if(!runtime||runtime.state==='incomplete')runtime=await offerRuntimeProvision(Boolean(runtime));if(!runtime)throw Error('Runtime installation or repair was cancelled');await managed.ensure({resume:true});status.text='$(shield) ATOF · connected';await refreshStatus();refreshCenter()}catch(error){if(error.state==='legacy-maintenance'){const action=await vscode.window.showWarningMessage('The installed legacy Python engine cannot resolve its registration. Update it using separately approved Python maintenance, or follow your approved Core Windows maintenance procedure.','Repair approved runtime','View instructions');if(action==='Repair approved runtime')await repairLegacyRuntime();else if(action==='View instructions')vscode.window.showInformationMessage('Close VS Code and IntelliJ. Download the matching approved ATOF-Core-Windows ZIP, extract it and run install_atof.cmd once as documented. Reopen VS Code. Do not remove runtime folders or change policies.');return;}safeError('ATOF runtime could not connect: '+String(error.message||'check organization publisher approval, folder permissions and runtime diagnostics'));}},'atof.updateRuntime':provisionRuntime,'atof.showUsage':()=>showUsage(status),'atof.connectUniversal':connectUniversal,'atof.connectCodex':()=>connectAgent(['codex_cli','codex_ide']),'atof.connectClaudeCode':()=>connectAgent(['claude_code_cli','claude_code_ide']),'atof.disconnectAgent':disconnectAgent,'atof.universalDiagnostics':universalDiagnostics,'atof.configureNative':onboard,'atof.removeNative':removeNative,'atof.nativeDiagnostics':diagnostic,'atof.showValidation':()=>validationOutput?.show(true),'atof.validateLocal':validateLocal,'atof.validateAgentDispatch':validateAgentDispatch,'atof.askCodexSelected':askCodexSelected,'atof.validateCopilot':()=>askAI(true),'atof.toggleOptimization':async()=>{await toggle(status,renderQuick);refreshCenter()},'atof.verify':verifyATOF,'atof.diagnostics':diagnostics,'atof.removeIntegration':disconnectCopilot,
    'atof.askAI':()=>askAI(false),'atof.optimizeSelection':optimizeSelection,'atof.cloudSelection':()=>cloudSelection(ctx),'atof.clearCloudCredential':async()=>{try{const url=require('./cloud-client').origin(config().get('cloudUrl','')||await vscode.window.showInputBox({prompt:'Cloud origin to forget'}));await ctx.secrets.delete('atof.cloud.'+url)}catch(_){safeError('Invalid cloud origin.')}},
    'atof.configureCopilot':configureCopilot,'atof.disableCopilot':disableCopilot};
  for(const [id,fn] of Object.entries(commands))ctx.subscriptions.push(vscode.commands.registerCommand(id,fn));
  try{
    const current=managed.discover(),bundle=path.join(ctx.extensionPath,'runtime','windows-x64'),manifest=JSON.parse(fs.readFileSync(path.join(bundle,'runtime-manifest.json'),'utf8'));
    const installed=JSON.parse(fs.readFileSync(path.join(path.dirname(current.python),'runtime-distribution.json'),'utf8'));
    const compare=(a,b)=>{const x=String(a).split('.').map(Number),y=String(b).split('.').map(Number);for(let i=0;i<3;i++)if((x[i]||0)!==(y[i]||0))return (x[i]||0)-(y[i]||0);return 0;};
    if(current&&manifest.production_status==='APPROVED'&&managed.compatibleVersion(manifest.runtime_version)&&compare(manifest.runtime_version,installed.runtime_version)>0)
      void vscode.window.showInformationMessage('An approved compatible ATOF runtime update is available.','Review Update').then(choice=>{if(choice==='Review Update')void vscode.commands.executeCommand('atof.updateRuntime')});
  }catch(_){}
}
function deactivate(){}
module.exports={activate,deactivate};
