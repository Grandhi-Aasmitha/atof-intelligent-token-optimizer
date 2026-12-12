'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {discover,compatibleVersion}=require('../managed-runtime');
const managed=require('../managed-runtime');
test('runtime version must match the compatible extension release line',()=>{
  assert.equal(compatibleVersion('0.18.0'),true);
  assert.equal(compatibleVersion('0.18.9'),true);
  assert.equal(compatibleVersion('0.19.0'),false);
  assert.equal(compatibleVersion('not-a-version'),false);
});
test('fixed discovery, no workspace executable path',()=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'atof-runtime-'));
  const previous=process.env.LOCALAPPDATA;process.env.LOCALAPPDATA='';
  try{
    assert.equal(discover(home),null);
    const root=path.join(home,'.atof','runtime'),python=path.join(root,'venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
    fs.mkdirSync(path.dirname(python),{recursive:true});fs.writeFileSync(python,'fixture');
    fs.writeFileSync(path.join(root,'runtime.json'),JSON.stringify({schema:'atof-local-runtime/1',id:'a'.repeat(32),port:8082,autostart:true,python:'untrusted.exe'}));
    assert.equal(discover(home).python,python);assert.equal(discover(home).origin,'http://127.0.0.1:8082');
  }finally{if(previous===undefined)delete process.env.LOCALAPPDATA;else process.env.LOCALAPPDATA=previous;fs.rmSync(home,{recursive:true,force:true})}
});
test('registered runtime with both executables missing is incomplete and repairable, not ENOENT',async()=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'atof-incomplete-')),envName=process.platform==='win32'?'LOCALAPPDATA':'HOME',previous=process.env[envName];
  process.env[envName]=home;
  const root=process.platform==='win32'?path.join(home,'ATOF','runtime'):path.join(home,'.atof','runtime');fs.mkdirSync(root,{recursive:true});
  fs.writeFileSync(path.join(root,'runtime.json'),JSON.stringify({schema:'atof-local-runtime/1',id:'f'.repeat(32),port:8222,autostart:true}));
  const installed=JSON.parse(fs.readFileSync(path.join(root,'runtime.json'),'utf8'));
  try{
    const found=discover(home);assert.equal(found.state,'incomplete');assert.equal(found.id,installed.id);assert.equal(fs.existsSync(found.python),false);
    let launches=0;await assert.rejects(managed.ensure({runCommand:async()=>{launches++}}),/both managed executables are missing/);assert.equal(launches,0);
    await assert.rejects(managed.provision({bundle:root,confirm:async()=>true,runCommand:async()=>{launches++}}),/BLOCKED|Windows x64/);
    assert.equal(launches,0);assert.equal(JSON.parse(fs.readFileSync(path.join(root,'runtime.json'),'utf8')).id,installed.id);
  }finally{if(previous===undefined)delete process.env[envName];else process.env[envName]=previous;fs.rmSync(home,{recursive:true,force:true})}
});
test('corrupted manifest and unsafe executable are distinct from missing executable',()=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'atof-stale-')),envName=process.platform==='win32'?'LOCALAPPDATA':'HOME',previous=process.env[envName];process.env[envName]=home;
  const root=process.platform==='win32'?path.join(home,'ATOF','runtime'):path.join(home,'.atof','runtime');fs.mkdirSync(root,{recursive:true});const config=path.join(root,'runtime.json');
  try{
    fs.writeFileSync(config,'{broken');assert.throws(()=>discover(home),e=>e.state==='corrupted');
    fs.writeFileSync(config,JSON.stringify({schema:'atof-local-runtime/1',id:'1'.repeat(32),port:8123,autostart:true}));
    const exe=path.join(root,'ATOF-Runtime.exe');fs.mkdirSync(exe);
    assert.throws(()=>discover(home),e=>e.state==='unsafe');
  }finally{if(previous===undefined)delete process.env[envName];else process.env[envName]=previous;fs.rmSync(home,{recursive:true,force:true})}
});
test('runtime startup is shared across windows and validates the service identity',async()=>{
  const localAppData=fs.mkdtempSync(path.join(os.tmpdir(),'atof-managed-start-'));
  const envName=process.platform==='win32'?'LOCALAPPDATA':'HOME';
  const previous=process.env[envName];
  process.env[envName]=localAppData;
  try{
    const root=process.platform==='win32'?path.join(localAppData,'ATOF','runtime'):path.join(localAppData,'.atof','runtime'),exe=path.join(root,'ATOF-Runtime.exe');
    fs.mkdirSync(root,{recursive:true});fs.writeFileSync(exe,'fixture');
    const config={schema:'atof-local-runtime/1',id:'b'.repeat(32),port:8197,autostart:true};
    fs.writeFileSync(path.join(root,'runtime.json'),JSON.stringify(config));
    let launches=0;
    const runCommand=async(_exe,args)=>{
      launches++;
      assert.deepEqual(args,['ensure']);
      await new Promise(resolve=>setTimeout(resolve,10));
      return {stdout:JSON.stringify({running:true,config})};
    };
    const requestRuntime=async(origin,route)=>{
      assert.equal(origin,'http://127.0.0.1:8197');
      assert.equal(route,'/v1/runtime/status');
      return {...config,version:'0.18.0'};
    };
    const [left,right]=await Promise.all([
      managed.ensure({runCommand,requestRuntime}),
      managed.ensure({runCommand,requestRuntime})
    ]);
    assert.equal(launches,1);
    assert.equal(left.id,config.id);
    assert.equal(right.port,8197);
  }finally{
    if(previous===undefined)delete process.env[envName];else process.env[envName]=previous;
    fs.rmSync(localAppData,{recursive:true,force:true});
  }
});
test('explicit runtime suspension is never resumed automatically',async()=>{
  const localAppData=fs.mkdtempSync(path.join(os.tmpdir(),'atof-managed-stop-'));
  const envName=process.platform==='win32'?'LOCALAPPDATA':'HOME';
  const previous=process.env[envName];
  process.env[envName]=localAppData;
  try{
    const root=process.platform==='win32'?path.join(localAppData,'ATOF','runtime'):path.join(localAppData,'.atof','runtime');
    fs.mkdirSync(root,{recursive:true});fs.writeFileSync(path.join(root,'ATOF-Runtime.exe'),'fixture');
    fs.writeFileSync(path.join(root,'runtime.json'),JSON.stringify({schema:'atof-local-runtime/1',id:'c'.repeat(32),port:8201,autostart:false}));
    let launches=0;
    await assert.rejects(managed.ensure({runCommand:async()=>{launches++;}}),/suspended/);
    assert.equal(launches,0);
  }finally{
    if(previous===undefined)delete process.env[envName];else process.env[envName]=previous;
    fs.rmSync(localAppData,{recursive:true,force:true});
  }
});
test('unsupported or unapproved bundles cannot launch the bundled provisioner',async()=>{
  const bundle=fs.mkdtempSync(path.join(os.tmpdir(),'atof-unapproved-'));
  fs.writeFileSync(path.join(bundle,'runtime-manifest.json'),JSON.stringify({schema:'atof-runtime-distribution/1',operating_system:'windows',architecture:'x64',runtime_version:'0.18.0',production_status:'BLOCKED',files:{}}));
  let launches=0;
  try{
    await assert.rejects(managed.provision({bundle,confirm:async()=>true,runCommand:async()=>{launches++}}),/BLOCKED|Windows x64/);
    assert.equal(launches,0);
  }finally{fs.rmSync(bundle,{recursive:true,force:true})}
});

test('exact duplicate migration selects existing Python, never a different or suspended registration',()=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'atof-duplicate-'));
 const current=path.join(root,'current'),old=path.join(root,'old'),python=path.join(old,'venv','Scripts','python.exe');
 fs.mkdirSync(current);fs.mkdirSync(path.dirname(python),{recursive:true});fs.writeFileSync(python,'fixture');
 const m={schema:'atof-local-runtime/1',id:'b'.repeat(32),port:8123,autostart:true};
 const write=(r,v)=>fs.writeFileSync(path.join(r,'runtime.json'),JSON.stringify(v));
 try{
   write(current,m);write(old,m);
   assert.equal(managed.discoverRoots(current,old,true).python,python);
   write(current,{...m,autostart:false});assert.equal(managed.discoverRoots(current,old,true).state,'incomplete');
   write(current,m);write(old,{...m,id:'c'.repeat(32)});assert.equal(managed.discoverRoots(current,old,true).state,'incomplete');
   write(old,m);fs.writeFileSync(path.join(current,'python-runtime-approval.json'),'{}');
   assert.equal(managed.discoverRoots(current,old,true).state,'incomplete');
 }finally{fs.rmSync(root,{recursive:true,force:true})}
});
