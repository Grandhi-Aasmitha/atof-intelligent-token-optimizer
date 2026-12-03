'use strict';
const vscode=require('vscode');
const path=require('node:path'),fs=require('node:fs'),os=require('node:os');
const {execFile}=require('node:child_process');
const {promisify}=require('node:util');
const {localOrigin}=require('./client');
const run=promisify(execFile);
const KEY='atof.universalClient';
const managed=require('./managed-runtime');

async function setup(ctx){
  if(!vscode.workspace.isTrusted||vscode.env.remoteName||vscode.workspace.workspaceFolders?.length!==1)
    throw Error('Open one trusted local project.');
  const root=fs.realpathSync(vscode.workspace.workspaceFolders[0].uri.fsPath);
  let port,python;
  const installed=managed.discover();
  if(installed){
    await vscode.window.withProgress({location:vscode.ProgressLocation.Notification,title:'ATOF: Starting shared runtime'},()=>managed.ensure({resume:true}));
    port=installed.port;python=installed.python;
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
  if(!path.isAbsolute(python)||!/^python(?:3(?:\.\d+)?)?(?:\.exe)?$/i.test(path.basename(python))||!fs.statSync(python).isFile())
    throw Error('Select the installed ATOF Python executable.');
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
  const target=path.join(process.env.COPILOT_HOME||path.join(os.homedir(),'.copilot'),'mcp-config.json');
  const consent=await vscode.window.showWarningMessage(
    'Register this project for local ATOF retrieval on port '+port+'? The personal Copilot Global file will receive one credential-free stdio entry.\n'+
    target+'\nApproved files:\n'+files.join('\n')+
    '\nThe grant is fixed to this project. Other Copilot sessions using the same personal profile can invoke it; disable the server outside this project. Close any open MCP config editor first. Existing ATOF entries are not overwritten.',
    {modal:true},'Connect Copilot');
  if(consent!=='Connect Copilot')return;
  if(!vscode.workspace.isTrusted||vscode.env.remoteName)return;
  const args=['-I','-m','atof.universal_onboard','--ide','vscode','--workspace',root,'--port',String(port),'--config',target,'--confirm'];
  for(const file of files)args.push('--allow',file);
  let result;
  try{
    result=await vscode.window.withProgress({location:vscode.ProgressLocation.Notification,title:'ATOF: Registering Copilot',cancellable:false},
      ()=>run(python,args,{timeout:30000,maxBuffer:65536,windowsHide:true,cwd:os.homedir()}));
  }catch(_){throw Error('Setup failed. Check the universal backend port, approved files, personal JSON and old ATOF entries.');}
  const data=JSON.parse(result.stdout);
  if(data.configured!==true||data.ide!=='vscode'||!/^vscode-[0-9a-f]{16}$/.test(data.client_id))throw Error('Registration unconfirmed.');
  await vscode.workspace.getConfiguration('atof').update('apiUrl','http://127.0.0.1:'+port,vscode.ConfigurationTarget.Global);
  await ctx.workspaceState.update(KEY,data.client_id);
  await vscode.commands.executeCommand('setContext','atof.universalConfigured',true);
  vscode.window.showInformationMessage('ATOF registered. Start a new Copilot harness session and approve the atof-universal MCP server. Discovery is not yet verified.','Open Universal Center')
    .then(a=>{if(a==='Open Universal Center')vscode.env.openExternal(vscode.Uri.parse('http://127.0.0.1:'+port+'/universal'))});
  return data;
}
module.exports={setup,KEY};
