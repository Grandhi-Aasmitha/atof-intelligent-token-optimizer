'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const crypto=require('node:crypto');
const {execFile}=require('node:child_process'),{promisify}=require('node:util');
const {request}=require('./client');
const run=promisify(execFile);
const extensionVersion=require('./package.json').version;
function discoveryError(state,message,cause){const error=new Error(message,{cause});error.state=state;error.code='ATOF_RUNTIME_'+state.toUpperCase();return error;}
function lstatOrMissing(file,state='permission'){
  try{return fs.lstatSync(file)}catch(error){if(error.code==='ENOENT')return null;if(error.code==='EACCES'||error.code==='EPERM')throw discoveryError(state,'Access to the managed ATOF runtime was denied. Check folder permissions or contact IT.',error);throw discoveryError('unsafe','The managed ATOF runtime path is unsafe or unavailable.',error)}
}
function compatibleVersion(version){
  const runtime=/^(\d+)\.(\d+)\.(\d+)/.exec(String(version||''));
  const extension=/^(\d+)\.(\d+)\.(\d+)/.exec(extensionVersion);
  return Boolean(runtime&&extension&&runtime[1]===extension[1]&&runtime[2]===extension[2]);
}
function discoverAt(root,windows=process.platform==='win32'){
  const file=path.join(root,'runtime.json'),stat=lstatOrMissing(file);
  if(!stat)return null;
  if(!stat.isFile()||stat.isSymbolicLink()||stat.size>4096)throw discoveryError('corrupted','The managed ATOF runtime manifest is invalid. Keep the runtime folder intact and contact IT for repair.');
  let realRoot;try{realRoot=fs.realpathSync(root)}catch(error){throw discoveryError(error.code==='EACCES'||error.code==='EPERM'?'permission':'unsafe','The managed ATOF runtime folder cannot be accessed safely.',error)}
  if(realRoot!==path.resolve(root))throw discoveryError('unsafe','The managed ATOF runtime folder resolves through an unsafe path.');
  let m;try{m=JSON.parse(fs.readFileSync(file,'utf8'))}catch(error){const denied=error.code==='EACCES'||error.code==='EPERM';throw discoveryError(denied?'permission':'corrupted',denied?'Access to the managed ATOF runtime manifest was denied. Check folder permissions or contact IT.':'The managed ATOF runtime manifest is unreadable or corrupted. Contact IT for repair.',error)}
  if(!m||typeof m!=='object'||m.schema!=='atof-local-runtime/1'||!/^[a-f0-9]{32}$/.test(m.id)||!Number.isInteger(m.port)||m.port<1||m.port>65535||typeof m.autostart!=='boolean')throw discoveryError('incompatible','The managed ATOF runtime manifest uses an unsupported format. Contact IT for an approved repair.');
  const packaged=path.join(root,'ATOF-Runtime.exe');
  const packagedStat=lstatOrMissing(packaged);
  if(packagedStat&&(!packagedStat.isFile()||packagedStat.isSymbolicLink()))throw discoveryError('unsafe','The managed ATOF runtime executable is linked or is not a regular file. Contact IT.');
  const isPackaged=Boolean(packagedStat);
  const python=isPackaged?packaged:path.join(root,'venv',windows?'Scripts/python.exe':'bin/python');
  let executable=packagedStat;
  if(!isPackaged)executable=lstatOrMissing(python);
  const relative=path.relative(root,python);
  if(path.isAbsolute(relative)||relative==='..'||relative.startsWith('..'+path.sep))throw discoveryError('unsafe','The managed ATOF executable path escapes its installation folder.');
  if(executable&&(!executable.isFile()||executable.isSymbolicLink()))throw discoveryError('unsafe','The managed ATOF executable is linked or is not a regular file. Contact IT.');
  if(executable){let real;try{real=fs.realpathSync(python)}catch(error){throw discoveryError(error.code==='EACCES'||error.code==='EPERM'?'permission':'unsafe','The managed ATOF executable cannot be accessed safely.',error)}if(real!==path.resolve(python))throw discoveryError('unsafe','The managed ATOF executable resolves through an unsafe path.');}
  const versionFile=path.join(root,'runtime-distribution.json');const versionStat=lstatOrMissing(versionFile);
  if(versionStat&&(!versionStat.isFile()||versionStat.isSymbolicLink()||versionStat.size>4096))throw discoveryError('corrupted','The installed runtime version record is invalid. Contact IT.');
  let installedVersion=null;if(versionStat){try{installedVersion=JSON.parse(fs.readFileSync(versionFile,'utf8')).runtime_version}catch(error){const denied=error.code==='EACCES'||error.code==='EPERM';throw discoveryError(denied?'permission':'corrupted',denied?'Access to the installed runtime version record was denied.':'The installed runtime version record is corrupted. Contact IT.',error)}}
  const state=!executable?'incomplete':!m.autostart?'suspended':installedVersion&&!compatibleVersion(installedVersion)?'incompatible':'registered';
  return {python,packaged:isPackaged,port:m.port,autostart:m.autostart,id:m.id,origin:'http://127.0.0.1:'+m.port,state,installedVersion};
}
function discoverRoots(installed,legacyRoot,windows=process.platform==='win32'){
  const current=discoverAt(installed,windows);
  if(path.resolve(installed)===path.resolve(legacyRoot))return current;
  if(!current)return discoverAt(legacyRoot,windows);
  if(current.state!=='incomplete')return current;
  // Recover only a manifest-only duplicate of the already registered Python
  // installation. Never select a different identity or another deployment
  // mode, and never skip corrupted, unsafe or denied files.
  for(const root of [installed,legacyRoot]){
    for(const marker of ['runtime-distribution.json','python-runtime-approval.json']){
      if(lstatOrMissing(path.join(root,marker)))return current;
    }
  }
  const old=discoverAt(legacyRoot,windows);
  if(old&&!old.packaged&&['registered','suspended'].includes(old.state)&&
     old.id===current.id&&old.port===current.port&&old.autostart===current.autostart)
    return old;
  return current;
}
function discover(home=os.homedir()){
  const windows=process.platform==='win32',local=process.env.LOCALAPPDATA;
  const legacy=path.join(home,'.atof','runtime');
  return discoverRoots(windows&&local?path.join(local,'ATOF','runtime'):legacy,legacy,windows);
}
let pending=null,last=null;
async function ensure({resume=false,runCommand=run,requestRuntime=request}={}){
  const m=discover();if(!m)return null;
  if(m.state==='incomplete')throw discoveryError('incomplete','ATOF runtime registration exists, but both managed executables are missing. Choose Repair Runtime to restore the bundled runtime safely.');
  if(m.state==='incompatible')throw discoveryError('incompatible','The installed ATOF runtime is incompatible with this IDE. Use Check for Runtime Updates to install the approved matching version.');
  if(!m.autostart&&!resume)throw Error('ATOF runtime suspended');
  if(pending)return pending;
  if(!resume&&last?.id===m.id&&last.port===m.port&&Date.now()-last.at<3000){
    try{const status=await requestRuntime(m.origin,'/v1/runtime/status');if(status.schema!=='atof-local-runtime/1'||status.id!==m.id||status.port!==m.port||!compatibleVersion(status.version))throw Error('Managed runtime identity check failed');return {...m,state:'healthy'};}catch(_){last=null;}
  }
  pending=(async()=>{
    let failure;
    for(let attempt=0;attempt<2;attempt++){
      try{
        const args=m.packaged?[resume?'start':'ensure']:['-I','-m','atof.runtime',resume?'start':'ensure'];
        const r=await runCommand(m.python,args,{cwd:os.homedir(),windowsHide:true,timeout:50000,maxBuffer:16384});
        const out=JSON.parse(r.stdout);
        if(!out.running||out.config.id!==m.id||out.config.port!==m.port)throw Error('Managed runtime identity did not match the validated manifest');
        const status=await requestRuntime(m.origin,'/v1/runtime/status');
        if(status.schema!=='atof-local-runtime/1'||status.id!==m.id||status.port!==m.port)throw Error('Managed runtime identity check failed');
        if(!compatibleVersion(status.version))throw Error('Installed ATOF runtime version '+String(status.version||'unknown')+' is incompatible with extension '+extensionVersion+'. Install the matching Team Edition runtime.');
        last={id:m.id,port:m.port,at:Date.now()};return {...discover(),state:'healthy'};
      }catch(error){
        if(String(error.stderr||error.message).includes('Use the installed managed runtime interpreter'))throw discoveryError('legacy-maintenance','Existing Python runtime needs the matching approved Core Windows maintenance update. The old engine cannot resolve its registered location.',error);
        failure=error.code==='ENOENT'?discoveryError('incomplete','The registered ATOF runtime executable disappeared. Choose Repair Runtime to restore the approved bundled runtime.',error):error;
        if(/incompatible with extension|identity check failed|identity did not match/.test(String(error.message)))break;
        if(attempt===0)await new Promise(resolve=>setTimeout(resolve,350));
      }
    }
    throw failure||Error('Managed runtime did not start');
  })();
  try{return await pending}finally{pending=null}
}
function verifyBundle(bundle,runCommand=run){
  if(process.platform!=='win32'||process.arch!=='x64')throw Error('Bundled runtime provisioning requires Windows x64.');
  let manifest;try{if(fs.realpathSync(bundle)!==path.resolve(bundle))throw Error('unsafe bundle path');manifest=JSON.parse(fs.readFileSync(path.join(bundle,'runtime-manifest.json'),'utf8'))}catch(error){if(error.code==='EACCES'||error.code==='EPERM')throw Error('Access to the bundled ATOF runtime was denied. Check IDE package permissions.');throw Error('Provisioning BLOCKED: the bundled runtime manifest is missing, corrupted or unsafe. Reinstall the approved IDE package or contact IT.');}
  if(manifest.production_status!=='APPROVED')throw Error('Provisioning BLOCKED: this runtime package is not organization-approved (production_status is BLOCKED). Ask IT to sign and approve the runtime publisher.');
  if(manifest.schema!=='atof-runtime-distribution/1'||manifest.operating_system!=='windows'||manifest.architecture!=='x64'||!compatibleVersion(manifest.runtime_version))throw Error('The bundled runtime is incompatible with this Windows x64 IDE package. Install a matching approved Team Edition build.');
  const entries=Object.entries(manifest.files||{});if(entries.length>1000||!entries.some(([relative])=>relative==='ATOF-Runtime.exe'))throw Error('Runtime manifest omits executable or exceeds safe file limits');
  for(const [relative,expected] of entries){
    if(typeof relative!=='string'||!expected||!Number.isSafeInteger(expected.size)||expected.size<0||typeof expected.sha256!=='string'||!/^[a-f0-9]{64}$/.test(expected.sha256))throw Error('Runtime manifest file metadata is invalid: '+relative);
    const file=path.resolve(bundle,relative),rel=path.relative(bundle,file);
    if(path.isAbsolute(rel)||rel==='..'||rel.startsWith('..'+path.sep))throw Error('Unsafe runtime bundle path: '+relative);
    let stat;try{stat=fs.lstatSync(file)}catch(error){if(error.code==='EACCES'||error.code==='EPERM')throw Error('Access to bundled runtime file was denied: '+relative);throw Error('Provisioning BLOCKED: bundled runtime file is missing: '+relative);}
    if(stat.isSymbolicLink()||!stat.isFile())throw Error('Unsafe runtime bundle file: '+relative);
    const bytes=fs.readFileSync(file);
    if(bytes.length!==expected.size||crypto.createHash('sha256').update(bytes).digest('hex')!==expected.sha256)throw Error('Runtime bundle checksum failed: '+relative);
  }
  const actual=[];const walk=dir=>{for(const entry of fs.readdirSync(dir,{withFileTypes:true})){const file=path.join(dir,entry.name);if(entry.isSymbolicLink())throw Error('Linked runtime bundle entries are forbidden');if(entry.isDirectory())walk(file);else if(entry.isFile()&&entry.name!=='runtime-manifest.json')actual.push(path.relative(bundle,file).split(path.sep).join('/'));}};walk(bundle);
  if(actual.sort().join('\n')!==entries.map(([name])=>name).sort().join('\n'))throw Error('Runtime bundle file set differs from its manifest');
  return runCommand('powershell.exe',['-NoProfile','-NonInteractive','-Command',
    "$ErrorActionPreference='Stop'; $p=Get-ItemProperty -LiteralPath 'HKLM:\\Software\\Policies\\ATOF'; $s=Get-AuthenticodeSignature -LiteralPath $args[0]; $a=@($p.ApprovedRuntimePublisherThumbprints -split '[;, ]+' | ForEach-Object {$_.Trim().ToUpper()}); if($s.Status -ne 'Valid' -or -not $s.SignerCertificate -or $s.SignerCertificate.Thumbprint.ToUpper() -notin $a -or $s.SignerCertificate.Thumbprint.ToUpper() -ne $args[1]){exit 19}; 'approved'",
    path.join(bundle,'ATOF-Runtime.exe'),String(manifest.publisher_thumbprint||'')],{windowsHide:true,timeout:20000}).then(()=>manifest).catch(()=>{throw Error('Provisioning BLOCKED: Windows did not confirm a valid Authenticode signature from the publisher approved in HKLM\\Software\\Policies\\ATOF\\ApprovedRuntimePublisherThumbprints. Contact IT; Windows security controls were left unchanged.')});
}
async function provision({bundle,confirm,runCommand=run,requestRuntime=request}={}){
  const manifest=await verifyBundle(bundle,runCommand),installed=discover();
  if(installed){
    const versionFile=path.join(path.dirname(installed.python),'runtime-distribution.json');
    if(installed.state!=='incomplete'&&fs.existsSync(versionFile)){
      const current=JSON.parse(fs.readFileSync(versionFile,'utf8'));
      if(current.runtime_version===manifest.runtime_version)return ensure({runCommand,requestRuntime});
    }
  }
  if(typeof confirm!=='function'||!await confirm())return null;
  const exe=path.join(bundle,'ATOF-Runtime.exe');
  await runCommand(exe,['provision','--bundle',bundle],{cwd:os.homedir(),windowsHide:true,timeout:120000,maxBuffer:16384});
  const installedNow=discover();
  return installedNow?.autostart?ensure({runCommand,requestRuntime}):installedNow;
}
module.exports={discover,discoverRoots,ensure,compatibleVersion,verifyBundle,provision};
