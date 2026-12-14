'use strict';
const path=require('node:path'),os=require('node:os');
const {execFile}=require('node:child_process'),{promisify}=require('node:util');
const run=promisify(execFile);
const managed=require('./managed-runtime');
const PREFLIGHT="$ErrorActionPreference='Stop'; $b=$env:ATOF_PYTHON_SETUP_BUNDLE; $p=Get-ItemProperty -LiteralPath 'HKLM:\\Software\\Policies\\ATOF'; $exe=[string]$p.ApprovedPythonExecutable; $eh=[string]$p.ApprovedPythonExecutableSha256; $mh=[string]$p.ApprovedPythonBundleSha256; if(-not [IO.Path]::IsPathRooted($exe) -or [IO.Path]::GetFileName($exe) -ine 'python.exe' -or $eh -notmatch '^[0-9a-fA-F]{64}$' -or $mh -notmatch '^[0-9a-fA-F]{64}$'){throw 'Approved Python deployment policy missing'}; $m=Join-Path $b 'python-manifest.json'; $s=Join-Path $b 'bootstrap.py'; if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ine $eh -or (Get-FileHash -LiteralPath $m -Algorithm SHA256).Hash -ine $mh){throw 'Python interpreter or release not approved'}; $data=Get-Content -LiteralPath $m -Raw | ConvertFrom-Json; if($data.schema -ne 'atof-python-bundle/1' -or (Get-FileHash -LiteralPath $s -Algorithm SHA256).Hash -ine $data.files.'bootstrap.py'.sha256){throw 'Python bootstrap integrity failed'}; [Console]::Write($exe)";
async function setup({bundle,confirm,runCommand=run,platform=process.platform,arch=process.arch,repairLegacy=false}){
  if(platform!=='win32'||arch!=='x64')throw Error('Approved Python deployment requires Windows x64');
  const existing=managed.discover();
  if(existing?.packaged)throw Error('Python setup will not replace a standalone runtime');
  if(repairLegacy&&(!existing||existing.state==='incomplete'))throw Error('Exact legacy Python registration required for repair');
  if(typeof confirm!=='function'||!await confirm())return null;
  const env={...process.env,ATOF_PYTHON_SETUP_BUNDLE:bundle};
  let result;
  try{result=await runCommand('powershell.exe',['-NoProfile','-NonInteractive','-Command',PREFLIGHT],{env,cwd:os.homedir(),windowsHide:true,timeout:30000,maxBuffer:8192})}
  catch(_){throw Error('Approved Python deployment is not configured or failed its integrity check. Contact your administrator; no fallback was attempted.')}
  const python=result.stdout.trim();
  if(!path.win32.isAbsolute(python)||path.win32.basename(python).toLowerCase()!=='python.exe')throw Error('Invalid approved Python interpreter');
  const args=['-I',path.join(bundle,'bootstrap.py'),'--bundle',bundle];
  if(repairLegacy)args.push('--repair-legacy');
  const resultSetup=await runCommand(python,args,{cwd:os.homedir(),windowsHide:true,timeout:480000,maxBuffer:65536});
  if(repairLegacy){const r=JSON.parse(resultSetup.stdout);if(r.repaired!==true||r.config?.id!==existing.id||r.config?.port!==existing.port||r.config?.autostart!==existing.autostart)throw Error('Legacy repair did not preserve registered identity');}
  const installed=managed.discover();
  if(!installed||installed.state==='incomplete'||installed.packaged)throw Error('Approved Python setup did not register a managed runtime');
  return installed.autostart?managed.ensure():installed;
}
module.exports={setup};
