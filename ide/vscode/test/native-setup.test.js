'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs/promises'),path=require('node:path'),os=require('node:os');
const {install,configured,inspect,EVENTS}=require('../native-setup');
test('workspace hook setup is idempotent and refuses modified existing file',async()=>{
 const root=await fs.mkdtemp(path.join(os.tmpdir(),'atof-hooks-'));
 try{
  const python=path.join(root,'python'),script=path.join(root,'native-hook.py');
  await fs.writeFile(python,'fixture');await fs.writeFile(script,'fixture');
  const file=await install(root,python,script,'http://127.0.0.1:8081');
  assert.equal(await configured(root),true);
  assert.equal(await inspect(root,script),'current_script_referenced');
  assert.equal(await inspect(root,path.join(root,'new-hook.py')),'stale_or_modified');
  assert.deepEqual(Object.keys(JSON.parse(await fs.readFile(file,'utf8')).hooks),EVENTS);
  assert.equal(await install(root,python,script,'http://127.0.0.1:8081'),file);
  await fs.writeFile(file,'{"custom":true}');
  assert.equal(await inspect(root,script),'invalid');
  await assert.rejects(install(root,python,script,'http://127.0.0.1:8081'));
  assert.equal(await fs.readFile(file,'utf8'),'{"custom":true}');
 }finally{await fs.rm(root,{recursive:true,force:true})}
});

test('phase4 exact managed hook configuration and safe removal',async()=>{
 const {exact,remove}=require('../native-setup');
 const root=await fs.mkdtemp(path.join(os.tmpdir(),'atof-managed-hooks-'));
 try{
  const python=path.join(root,'python'),script=path.join(root,'native_hook.py'),origin='http://127.0.0.1:8080';
  await fs.writeFile(python,'fixture');await fs.writeFile(script,'fixture');
  assert.equal(await exact(root,python,script,origin,true),'missing');
  const file=await install(root,python,script,origin,true);
  assert.equal(await exact(root,python,script,origin,true),'configured');
  assert.equal(JSON.parse(await fs.readFile(file,'utf8')).hooks.postToolUse[0].env.ATOF_NATIVE_MANAGED,'1');
  assert.equal(await exact(root,python,script,origin,false),'conflict');
  await assert.rejects(remove(root,python,script,origin,false));
  assert.equal(await remove(root,python,script,origin,true),true);
  assert.equal(await exact(root,python,script,origin,true),'missing');
 }finally{await fs.rm(root,{recursive:true,force:true})}
});

test('packaged managed runtime hooks use the frozen runtime subcommand',async()=>{
 const {configuration,install,exact,remove}=require('../native-setup');
 const root=await fs.mkdtemp(path.join(os.tmpdir(),'atof-frozen-hooks-'));
 try{
  const runtime=path.join(root,'ATOF-Runtime.exe'),origin='http://127.0.0.1:8082';
  await fs.writeFile(runtime,'fixture');
  const value=configuration(root,runtime,null,origin,true,true);
  const hook=value.hooks.userPromptSubmitted[0];
  assert.match(hook.command,/ATOF-Runtime\.exe.*hook.*userPromptSubmitted/);
  assert.match(hook.powershell,/ATOF-Runtime\.exe.*hook.*userPromptSubmitted/);
  assert.equal(hook.env.ATOF_NATIVE_MANAGED,'1');
  await install(root,runtime,null,origin,true,true);
  assert.equal(await exact(root,runtime,null,origin,true,true),'configured');
  assert.equal(await remove(root,runtime,null,origin,true,true),true);
 }finally{await fs.rm(root,{recursive:true,force:true})}
});
