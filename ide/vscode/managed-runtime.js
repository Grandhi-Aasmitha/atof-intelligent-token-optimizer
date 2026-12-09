'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {execFile}=require('node:child_process'),{promisify}=require('node:util');
const run=promisify(execFile);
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
  const python=fs.existsSync(packaged)?packaged:path.join(root,'venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
  if(!fs.statSync(python).isFile())throw Error('Repair the installed runtime');
  return {python,packaged:fs.existsSync(packaged),port:m.port,autostart:m.autostart,id:m.id,origin:'http://127.0.0.1:'+m.port};
}
let pending=null,last=null;
async function ensure({resume=false}={}){
  const m=discover();if(!m)return null;
  if(!m.autostart&&!resume)throw Error('ATOF runtime suspended');
  if(!resume&&last?.id===m.id&&Date.now()-last.at<3000)return m;
  if(pending)return pending;
  pending=(async()=>{
    const args=m.packaged?[resume?'start':'ensure']:['-I','-m','atof.runtime',resume?'start':'ensure'];
    const r=await run(m.python,args,{cwd:os.homedir(),windowsHide:true,timeout:50000,maxBuffer:16384,env:{...process.env,...(m.packaged?{ATOF_PACKAGED_RUNTIME:'1'}:{})}});
    const out=JSON.parse(r.stdout);
    if(!out.running||out.config.id!==m.id||out.config.port!==m.port)throw Error('Managed runtime not verified');
    last={id:m.id,at:Date.now()};return discover();
  })();
  try{return await pending}finally{pending=null}
}
module.exports={discover,ensure};
