'use strict';
const path=require('node:path'),os=require('node:os'),fs=require('node:fs');
const {execFile}=require('node:child_process'),{promisify}=require('node:util');
const managed=require('./managed-runtime');
const run=promisify(execFile);
async function setup({runtimeDir,confirm,runCommand=run,discover=managed.discover,ensure=managed.ensure,platform=process.platform,arch=process.arch}){
  if(platform!=='win32'||arch!=='x64')throw Error('Embedded Python requires Windows x64');
  if(discover())throw Error('Existing runtime requires approved maintenance; no replacement attempted');
  if(typeof confirm!=='function'||!await confirm())return null;
  const bundle=path.join(runtimeDir,'windows-embedded-x64'),script=path.join(runtimeDir,'embedded_setup.ps1');
  if(!fs.existsSync(path.join(bundle,'embedded-manifest.json'))||!fs.existsSync(script))throw Error('Embedded runtime bundle missing');
  const r=await runCommand('powershell.exe',['-NoProfile','-NonInteractive','-File',script,'-Bundle',bundle],{cwd:os.homedir(),windowsHide:true,timeout:480000,maxBuffer:65536});
  const out=JSON.parse(r.stdout),installed=discover();
  if(!out.running||!installed||out.config.id!==installed.id||out.config.port!==installed.port||installed.packaged)throw Error('Embedded runtime identity mismatch');
  return ensure();
}
module.exports={setup};
