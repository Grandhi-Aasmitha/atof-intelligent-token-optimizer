'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {discover}=require('../managed-runtime');
test('fixed discovery, no workspace executable path',()=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'atof-runtime-'));
  try{
    assert.equal(discover(home),null);
    const root=path.join(home,'.atof','runtime'),python=path.join(root,'venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
    fs.mkdirSync(path.dirname(python),{recursive:true});fs.writeFileSync(python,'fixture');
    fs.writeFileSync(path.join(root,'runtime.json'),JSON.stringify({schema:'atof-local-runtime/1',id:'a'.repeat(32),port:8082,autostart:true,python:'untrusted.exe'}));
    assert.equal(discover(home).python,python);assert.equal(discover(home).origin,'http://127.0.0.1:8082');
  }finally{fs.rmSync(home,{recursive:true,force:true})}
});
