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
