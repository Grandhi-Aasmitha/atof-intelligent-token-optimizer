'use strict';
const vscode=require('vscode');
const path=require('node:path'),fs=require('node:fs'),os=require('node:os');
const {execFile}=require('node:child_process');
const {promisify}=require('node:util');
const {localOrigin}=require('./client');
const run=promisify(execFile);
const KEY='atof.universalClient';
const managed=require('./managed-runtime');
function copilotDetected(){return Boolean(vscode.extensions.getExtension('GitHub.copilot-chat')||vscode.extensions.getExtension('GitHub.copilot'));}
async function onboardCommand(executable,args,packaged=false){
  return run(executable,packaged?['onboard',...args]:['-I','-m','atof.universal_onboard',...args],
    {timeout:30000,maxBuffer:65536,windowsHide:true,cwd:os.homedir()});
}
async function inspect(python,root,port,target,packaged=false){
  const args=['--ide','vscode','--workspace',root,'--port',String(port),'--config',target,'--inspect'];
  const r=await onboardCommand(python,args,packaged);
  return JSON.parse(r.stdout);
}
async function remember(ctx,data,port){
  await vscode.workspace.getConfiguration('atof').update('apiUrl','http://127.0.0.1:'+port,vscode.ConfigurationTarget.Global);
  await ctx.workspaceState.update(KEY,data.client_id);
  await vscode.commands.executeCommand('setContext','atof.universalConfigured',true);
}
async function restore(ctx){
  if(!copilotDetected()||!vscode.workspace.isTrusted||vscode.env.remoteName||vscode.workspace.workspaceFolders?.length!==1)return null;
  const m=managed.discover();if(!m||!m.autostart)return null;
  await managed.ensure();
  const root=fs.realpathSync(vscode.workspace.workspaceFolders[0].uri.fsPath);
  const target=path.join(process.env.COPILOT_HOME||path.join(os.homedir(),'.copilot'),'mcp-config.json');
  const data=await inspect(m.python,root,m.port,target,m.packaged);
  if(data.state==='registered'){await remember(ctx,data,m.port);return data;}
  if(['not_configured','conflict'].includes(data.state)){await ctx.workspaceState.update(KEY,undefined);await vscode.commands.executeCommand('setContext','atof.universalConfigured',false);}
  return data;
}

async function setup(ctx){
  if(!vscode.workspace.isTrusted||vscode.env.remoteName||vscode.workspace.workspaceFolders?.length!==1)
    throw Error('Open one trusted local project.');
  if(!copilotDetected())throw Error('GitHub Copilot extension not detected. Install and sign in to Copilot normally first.');
  const root=fs.realpathSync(vscode.workspace.workspaceFolders[0].uri.fsPath);
  let port,python,packaged=false;
  const installed=managed.discover();
  if(installed){
    await vscode.window.withProgress({location:vscode.ProgressLocation.Notification,title:'ATOF: Checking shared runtime'},()=>managed.ensure());
    port=installed.port;python=installed.python;
    packaged=installed.packaged;
  }else{
    const current=vscode.workspace.getConfiguration('atof').get('apiUrl','http://127.0.0.1:8080');
    const selectedPort=await vscode.window.showInputBox({title:'ATOF universal backend port',value:new URL(localOrigin(current)).port||'8080',
      validateInput:s=>/^\d{1,5}$/.test(s)&&Number(s)>0&&Number(s)<=65535?undefined:'Enter a port from 1 to 65535'});
    if(!selectedPort)return;
    port=Number(selectedPort);
    const pythonPick=await vscode.window.showOpenDialog({canSelectFiles:true,canSelectMany:false,canSelectFolders:false,openLabel:'Select installed ATOF .venv Python'});
    if(!pythonPick?.length||pythonPick[0].scheme!=='file')return;
    python=pythonPick[0].fsPath;
  }
  if(!path.isAbsolute(python)||!(packaged?path.basename(python).toLowerCase()==='atof-runtime.exe':/^python(?:3(?:\.\d+)?)?(?:\.exe)?$/i.test(path.basename(python)))||!fs.statSync(python).isFile())
    throw Error('Select the installed ATOF Python executable.');
  const target=path.join(process.env.COPILOT_HOME||path.join(os.homedir(),'.copilot'),'mcp-config.json');
  const existing=await inspect(python,root,port,target,packaged);
  if(existing.state==='registered'){
    await remember(ctx,existing,port);
    vscode.window.showInformationMessage('ATOF already registered for this project. No repeated setup required. Approve/start the server in Copilot if needed.');
    return existing;
  }
  if(existing.state!=='not_configured')throw Error('Existing ATOF entry belongs to another scope or is invalid. Review and revoke/remove it before connecting.');
  const selected=await vscode.window.showOpenDialog({canSelectFiles:true,canSelectMany:true,canSelectFolders:false,
    defaultUri:vscode.Uri.file(root),openLabel:'Approve files for Copilot ATOF retrieval'});
  if(!selected?.length)return;
  const files=selected.map(u=>{
    if(u.scheme!=='file')throw Error('Only local files supported.');
    const rel=path.relative(root,u.fsPath);
    if(!rel||path.isAbsolute(rel)||rel==='..'||rel.startsWith('..'+path.sep))throw Error('Select files inside this project.');
    return rel.split(path.sep).join('/');
  });
  if(files.length>256)throw Error('Approve at most 256 files.');
  const consent=await vscode.window.showWarningMessage(
    'Register this project for local ATOF retrieval on port '+port+'? The personal Copilot Global file will receive one credential-free stdio entry.\n'+
    target+'\nApproved files:\n'+files.join('\n')+
    '\nThe grant is fixed to this project. Other Copilot sessions using the same personal profile can invoke it; disable the server outside this project. Close any open MCP config editor first. Existing ATOF entries are not overwritten.',
    {modal:true},'Connect Copilot');
  if(consent!=='Connect Copilot')return;
  if(!vscode.workspace.isTrusted||vscode.env.remoteName)return;
  const args=['--ide','vscode','--workspace',root,'--port',String(port),'--config',target,'--confirm'];
  for(const file of files)args.push('--allow',file);
  let result;
  try{
    result=await vscode.window.withProgress({location:vscode.ProgressLocation.Notification,title:'ATOF: Registering Copilot',cancellable:false},
      ()=>onboardCommand(python,args,packaged));
  }catch(_){throw Error('Setup failed. Check the universal backend port, approved files, personal JSON and old ATOF entries.');}
  const data=JSON.parse(result.stdout);
  if(data.configured!==true||data.ide!=='vscode'||!/^vscode-[0-9a-f]{16}$/.test(data.client_id))throw Error('Registration unconfirmed.');
  await remember(ctx,data,port);
  vscode.window.showInformationMessage('ATOF registered. Start a new Copilot harness session and approve the atof-universal MCP server. Discovery is not yet verified.','Open Universal Center')
    .then(a=>{if(a==='Open Universal Center')vscode.env.openExternal(vscode.Uri.parse('http://127.0.0.1:'+port+'/universal'))});
  return data;
}
async function disconnect(ctx){
  if(!vscode.workspace.isTrusted||vscode.env.remoteName||vscode.workspace.workspaceFolders?.length!==1)
    throw Error('Open one trusted local project before disconnecting.');
  const root=fs.realpathSync(vscode.workspace.workspaceFolders[0].uri.fsPath);
  let executable,packaged=false;
  const installed=managed.discover();
  if(installed){executable=installed.python;packaged=installed.packaged;}
  else{
    const selected=await vscode.window.showOpenDialog({canSelectFiles:true,canSelectMany:false,canSelectFolders:false,openLabel:'Select the existing ATOF virtual environment Python'});
    if(!selected?.length||selected[0].scheme!=='file')return null;
    executable=selected[0].fsPath;
  }
  const target=path.join(process.env.COPILOT_HOME||path.join(os.homedir(),'.copilot'),'mcp-config.json');
  const confirmed=await vscode.window.showWarningMessage('Remove only the exact ATOF Copilot server entry for this project and revoke its local grant? Other Copilot settings and servers are preserved.',{modal:true},'Disconnect ATOF');
  if(confirmed!=='Disconnect ATOF')return null;
  const args=['--ide','vscode','--workspace',root,'--config',target,'--remove'];
  const result=await onboardCommand(executable,args,packaged);
  const data=JSON.parse(result.stdout);
  await ctx.workspaceState.update(KEY,undefined);
  await vscode.commands.executeCommand('setContext','atof.universalConfigured',false);
  return data;
}
async function agentCommand(m,args){
  if(!m?.packaged||!['atof-runtime.exe','atof-runtime'].includes(path.basename(m.python).toLowerCase()))throw Error('Install the self-contained Team Edition runtime first.');
  return run(m.python,['agent-onboard',...args],{timeout:30000,maxBuffer:65536,windowsHide:true,cwd:os.homedir()});
}
async function connectAgent(ctx,surface){
  if(!vscode.workspace.isTrusted||vscode.env.remoteName||vscode.workspace.workspaceFolders?.length!==1)throw Error('Open one trusted local workspace. Cloud and remote workspaces cannot use the local runtime.');
  const m=managed.discover();if(!m)throw Error('Install the Team Edition Windows runtime first.');await managed.ensure();
  const root=fs.realpathSync(vscode.workspace.workspaceFolders[0].uri.fsPath);
  const selected=await vscode.window.showOpenDialog({canSelectFiles:true,canSelectMany:true,canSelectFolders:false,defaultUri:vscode.Uri.file(root),openLabel:'Approve files for local ATOF retrieval'});
  if(!selected?.length)return null;
  const files=selected.map(file=>{if(file.scheme!=='file')throw Error('Only local files can be approved.');const rel=path.relative(root,file.fsPath);if(!rel||path.isAbsolute(rel)||rel==='..'||rel.startsWith('..'+path.sep))throw Error('Select files inside this workspace.');return rel.split(path.sep).join('/')});
  if(files.length>256)throw Error('Approve at most 256 files.');
  const agent=surface.startsWith('codex')?'Codex':'Claude Code';
  const ok=await vscode.window.showWarningMessage('Connect '+agent+' to the shared local ATOF runtime for this project? Its documented MCP configuration will receive one ATOF stdio server. Existing agent authentication is not read or changed. Tool discovery and invocation are not assumed.\n\nApproved files:\n'+files.join('\n'),{modal:true},'Connect '+agent);
  if(ok!=='Connect '+agent)return null;
  if(!vscode.workspace.isTrusted||vscode.env.remoteName)throw Error('Workspace trust changed during setup.');
  const args=['connect','--surface',surface,'--workspace',root,'--port',String(m.port),'--confirm'];for(const file of files)args.push('--allow',file);
  try{
    const result=await vscode.window.withProgress({location:vscode.ProgressLocation.Notification,title:'ATOF: Registering '+agent,cancellable:false},()=>agentCommand(m,args));
    const data=JSON.parse(result.stdout);if(data.registered!==true||data.surface!==surface||data.tool_discovery!=='not_observed')throw Error('Registration response was not valid.');
    await vscode.window.showInformationMessage(agent+' is registered for this project. MCP discovery and invocation have not yet been observed.');return data;
  }catch(_){throw Error(agent+' setup failed. Check that it is installed and its documented MCP CLI is available. Existing settings are preserved on setup failure.');}
}
async function disconnectAgent(ctx,surface){
  if(!vscode.workspace.isTrusted||vscode.env.remoteName||vscode.workspace.workspaceFolders?.length!==1)throw Error('Open one trusted local workspace.');
  const m=managed.discover();if(!m)throw Error('Install the Team Edition runtime before disconnecting.');await managed.ensure();
  const root=fs.realpathSync(vscode.workspace.workspaceFolders[0].uri.fsPath),agent=surface.startsWith('codex')?'Codex':'Claude Code';
  const ok=await vscode.window.showWarningMessage('Remove only this '+agent+' ATOF MCP entry and revoke this workspace grant? Other MCP servers, authentication and reports are retained.',{modal:true},'Disconnect '+agent);
  if(ok!=='Disconnect '+agent)return null;
  const result=await agentCommand(m,['disconnect','--surface',surface,'--workspace',root]);
  const data=JSON.parse(result.stdout);if(data.removed!==true||data.surface!==surface)throw Error('Disconnect was not confirmed; authorization was retained.');return data;
}
module.exports={setup,restore,disconnect,connectAgent,disconnectAgent,copilotDetected,KEY};
