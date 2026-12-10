'use strict';
// One dedicated managed workspace file. Never modify global policy or other hooks.
const fs=require('node:fs/promises'),path=require('node:path'),crypto=require('node:crypto');
const EVENTS=['sessionStart','userPromptSubmitted','userPromptTransformed','postToolUse','postToolUseFailure','sessionEnd'];
const NAME='atof-native-local.json';
const hash=s=>crypto.createHash('sha256').update(s).digest('hex');
const workspaceRef=root=>hash(process.platform==='win32'?root.toLowerCase():root);
const posix=s=>"'"+s.replace(/'/g,"'\\''")+"'";
const ps=s=>"'"+s.replace(/'/g,"''")+"'";
function configuration(root,python,script,origin,managed=false,packaged=false){
  if([root,python].some(s=>typeof s!=='string'||!path.isAbsolute(s)||/[\r\n\0]/.test(s))||
     (!packaged&&(typeof script!=='string'||!path.isAbsolute(script)||/[\r\n\0]/.test(script)))||
     (packaged&&!managed))throw Error('Absolute paths required');
  const args=event=>packaged?[python,'hook',event]:[python,'-I',script,event];
  return {version:1,hooks:Object.fromEntries(EVENTS.map(event=>[event,[{type:'command',command:args(event).map(posix).join(' '),powershell:'& '+args(event).map(ps).join(' '),cwd:root,timeoutSec:15,env:{ATOF_NATIVE_WORKSPACE:root,ATOF_NATIVE_ORIGIN:origin,...(managed?{ATOF_NATIVE_MANAGED:'1'}:{})}}]]))};
}
async function folder(root,create=false){
  const actual=await fs.realpath(root);
  if(path.relative(root,actual)!==''||path.parse(actual).root===actual)throw Error('Linked or root workspace not allowed');
  let current=actual;
  for(const name of ['.github','hooks']){
    current=path.join(current,name);
    if(create)try{await fs.mkdir(current)}catch(e){if(e.code!=='EEXIST')throw e}
    const st=await fs.lstat(current);
    if(!st.isDirectory()||st.isSymbolicLink()||path.relative(current,await fs.realpath(current))!=='')throw Error('Linked hook directory not allowed');
  }
  return current;
}
async function install(root,python,script,origin,managed=false,packaged=false){
  for(const file of packaged?[python]:[python,script])if(!(await fs.stat(file)).isFile())throw Error('Missing executable or hook');
  const dir=await folder(root,true),target=path.join(dir,NAME),data=JSON.stringify(configuration(root,python,script,origin,managed,packaged),null,2)+'\n';
  try{await fs.writeFile(target,data,{flag:'wx',mode:0o600});return target}
  catch(e){
    if(e.code!=='EEXIST')throw e;
    const st=await fs.lstat(target);
    if(!st.isFile()||st.isSymbolicLink()||st.size>100000||await fs.readFile(target,'utf8')!==data)throw Error('Existing hook differs; review it manually, no overwrite');
    return target;
  }
}
async function configured(root){
  try{const target=path.join(await folder(root),NAME);const st=await fs.lstat(target);return st.isFile()&&!st.isSymbolicLink()}catch(_){return false}
}
async function inspect(root,script){
  try{
    const target=path.join(await folder(root),NAME);
    const st=await fs.lstat(target);
    if(!st.isFile()||st.isSymbolicLink()||st.size>100000)return 'invalid';
    const data=JSON.parse(await fs.readFile(target,'utf8'));
    if(data.version!==1||!data.hooks||!EVENTS.every(e=>Array.isArray(data.hooks[e])&&data.hooks[e].length===1))return 'invalid';
    const present=EVENTS.every(e=>{
      const h=data.hooks[e][0];
      return h.type==='command'&&typeof h.command==='string'&&h.command.includes(posix(script))&&
             typeof h.powershell==='string'&&h.powershell.includes(ps(script));
    });
    return present?'current_script_referenced':'stale_or_modified';
  }catch(e){return e.code==='ENOENT'?'missing':'invalid'}
}
async function exact(root,python,script,origin,managed=false,packaged=false){
  try{
    const target=path.join(await folder(root),NAME),st=await fs.lstat(target);
    if(!st.isFile()||st.isSymbolicLink()||st.size>100000)return 'conflict';
    return await fs.readFile(target,'utf8')===JSON.stringify(configuration(root,python,script,origin,managed,packaged),null,2)+'\n'?'configured':'conflict';
  }catch(e){return e.code==='ENOENT'?'missing':'conflict'}
}
async function remove(root,python,script,origin,managed=false,packaged=false){
  const state=await exact(root,python,script,origin,managed,packaged);
  if(state==='missing')return false;
  if(state!=='configured')throw Error('Modified hook; review manually');
  await fs.unlink(path.join(await folder(root),NAME));return true;
}
module.exports={install,configured,configuration,workspaceRef,inspect,exact,remove,EVENTS};
