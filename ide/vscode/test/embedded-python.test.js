'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {setup}=require('../embedded-python');
test('embedded setup is consented, validates registration, never falls back',async()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'atof-embedded-'));
 try{
   fs.mkdirSync(path.join(root,'windows-embedded-x64'));fs.writeFileSync(path.join(root,'windows-embedded-x64','embedded-manifest.json'),'{}');
   fs.writeFileSync(path.join(root,'embedded_setup.ps1'),'fixture');
   let calls=0,m=null;
   const installed={id:'a'.repeat(32),port:8123,packaged:false};
   const args={runtimeDir:root,platform:'win32',arch:'x64',discover:()=>m,ensure:async()=>({...installed,state:'healthy'}),confirm:async()=>true,
     runCommand:async(exe,a)=>{calls++;assert.equal(exe,'powershell.exe');assert.ok(a.includes('-File'));m=installed;return{stdout:JSON.stringify({running:true,config:installed})}}};
   assert.equal(await setup({...args,confirm:async()=>false}),null);assert.equal(calls,0);
   await assert.rejects(setup({...args,runCommand:async()=>{throw Error('approval denied')}}),/approval denied/);assert.equal(m,null);
   assert.equal((await setup(args)).state,'healthy');assert.equal(calls,1);
   await assert.rejects(setup(args),/Existing runtime/);assert.equal(calls,1);
 }finally{fs.rmSync(root,{recursive:true,force:true})}
});
