'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const crypto=require('node:crypto');
const {execFile}=require('node:child_process'),{promisify}=require('node:util');
const {request}=require('./client');
const run=promisify(execFile);
const extensionVersion=require('./package.json').version;
function compatibleVersion(version){
  const runtime=/^(\d+)\.(\d+)\.(\d+)/.exec(String(version||''));
  const extension=/^(\d+)\.(\d+)\.(\d+)/.exec(extensionVersion);
  return Boolean(runtime&&extension&&runtime[1]===extension[1]&&runtime[2]===extension[2]);
}
function discover(home=os.homedir()){
  const localAppData=process.env.LOCALAPPDATA;
  const installed=process.platform==='win32'&&localAppData
    ?path.join(localAppData,'ATOF','runtime')
    :path.join(home,'.atof','runtime');
  const legacyRoot=path.join(home,'.atof','runtime');
  let root=installed,file=path.join(installed,'runtime.json');
  if(!fs.existsSync(file)&&fs.existsSync(path.join(legacyRoot,'runtime.json'))){root=legacyRoot;file=path.join(legacyRoot,'runtime.json')}
  if(!fs.existsSync(file))return null;
  const stat=fs.lstatSync(file);
  if(!stat.isFile()||stat.isSymbolicLink()||stat.size>4096||fs.realpathSync(root)!==path.resolve(root))throw Error('Invalid managed runtime');
  const m=JSON.parse(fs.readFileSync(file,'utf8'));
  if(m.schema!=='atof-local-runtime/1'||!/^[a-f0-9]{32}$/.test(m.id)||!Number.isInteger(m.port)||m.port<1||m.port>65535||typeof m.autostart!=='boolean')throw Error('Invalid managed runtime');
  const packaged=path.join(root,'ATOF-Runtime.exe');
  const isPackaged=fs.existsSync(packaged);
  const python=isPackaged?packaged:path.join(root,'venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
  const executable=fs.lstatSync(python),relative=path.relative(root,python);
  if(!executable.isFile()||executable.isSymbolicLink()||path.isAbsolute(relative)||relative==='..'||relative.startsWith('..'+path.sep)||fs.realpathSync(python)!==path.resolve(python))throw Error('Repair the installed runtime');
  return {python,packaged:isPackaged,port:m.port,autostart:m.autostart,id:m.id,origin:'http://127.0.0.1:'+m.port};
}
let pending=null,last=null;
async function ensure({resume=false,runCommand=run,requestRuntime=request}={}){
  const m=discover();if(!m)return null;
  if(!m.autostart&&!resume)throw Error('ATOF runtime suspended');
  if(!resume&&last?.id===m.id&&Date.now()-last.at<3000)return m;
  if(pending)return pending;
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
        last={id:m.id,at:Date.now()};return discover();
      }catch(error){
        failure=error;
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
  const manifest=JSON.parse(fs.readFileSync(path.join(bundle,'runtime-manifest.json'),'utf8'));
  if(manifest.schema!=='atof-runtime-distribution/1'||manifest.operating_system!=='windows'||manifest.architecture!=='x64'||!compatibleVersion(manifest.runtime_version)||manifest.production_status!=='APPROVED')throw Error('The bundled runtime is not approved or compatible. Contact your ATOF administrator.');
  const entries=Object.entries(manifest.files||{});if(!entries.some(([relative])=>relative==='ATOF-Runtime.exe'))throw Error('Runtime manifest omits executable');
  for(const [relative,expected] of entries){
    const file=path.resolve(bundle,relative),rel=path.relative(bundle,file);
    if(path.isAbsolute(rel)||rel==='..'||rel.startsWith('..'+path.sep)||fs.lstatSync(file).isSymbolicLink()||!fs.statSync(file).isFile())throw Error('Unsafe runtime bundle file: '+relative);
    const bytes=fs.readFileSync(file);
    if(bytes.length!==expected.size||crypto.createHash('sha256').update(bytes).digest('hex')!==expected.sha256)throw Error('Runtime bundle checksum failed: '+relative);
  }
  const actual=[];const walk=dir=>{for(const entry of fs.readdirSync(dir,{withFileTypes:true})){const file=path.join(dir,entry.name);if(entry.isSymbolicLink())throw Error('Linked runtime bundle entries are forbidden');if(entry.isDirectory())walk(file);else if(entry.isFile()&&entry.name!=='runtime-manifest.json')actual.push(path.relative(bundle,file).split(path.sep).join('/'));}};walk(bundle);
  if(actual.sort().join('\n')!==entries.map(([name])=>name).sort().join('\n'))throw Error('Runtime bundle file set differs from its manifest');
  return runCommand('powershell.exe',['-NoProfile','-NonInteractive','-Command',
    "$ErrorActionPreference='Stop'; $p=Get-ItemProperty -LiteralPath 'HKLM:\\Software\\Policies\\ATOF'; $s=Get-AuthenticodeSignature -LiteralPath $args[0]; $a=@($p.ApprovedRuntimePublisherThumbprints -split '[;, ]+' | ForEach-Object {$_.Trim().ToUpper()}); if($s.Status -ne 'Valid' -or -not $s.SignerCertificate -or $s.SignerCertificate.Thumbprint.ToUpper() -notin $a -or $s.SignerCertificate.Thumbprint.ToUpper() -ne $args[1]){exit 19}; 'approved'",
    path.join(bundle,'ATOF-Runtime.exe'),String(manifest.publisher_thumbprint||'')],{windowsHide:true,timeout:20000}).then(()=>manifest).catch(()=>{throw Error('Runtime publisher is not approved by your organization. Contact IT; provisioning was blocked.')});
}
async function provision({bundle,confirm,runCommand=run,requestRuntime=request}={}){
  const manifest=await verifyBundle(bundle,runCommand),installed=discover();
  if(installed){
    const versionFile=path.join(path.dirname(installed.python),'runtime-distribution.json');
    if(fs.existsSync(versionFile)){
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
module.exports={discover,ensure,compatibleVersion,verifyBundle,provision};
