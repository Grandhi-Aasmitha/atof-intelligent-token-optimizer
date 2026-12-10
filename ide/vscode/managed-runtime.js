'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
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
module.exports={discover,ensure,compatibleVersion};
