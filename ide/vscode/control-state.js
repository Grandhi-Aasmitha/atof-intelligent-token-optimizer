'use strict';
// Effective policy is authoritative. Never coerce missing/string values to ON.
function state(control){
  if(control?.available!==true||typeof control.settings?.enabled!=='boolean')return {label:'UNAVAILABLE',enabled:null,reason:'Local control settings unavailable or invalid',locked:true};
  const enterprise=control.enterprise_policy;
  if(enterprise?.managed===true&&enterprise.enabled!==true)return {label:'BLOCKED',enabled:false,reason:enterprise.reason==='lease_unavailable'?'Enterprise policy lease unavailable':'Disabled by enterprise policy',locked:true};
  return {label:control.settings.enabled?'ON':'OFF',enabled:control.settings.enabled,reason:control.settings.enabled?'Local optimization enabled for supported paths':'Local optimization disabled',locked:false};
}
async function readControl(api){
  // A configured legacy development service may have no managed manifest.
  // Check its actual health as well as the control contract.
  const health=await api('/health');
  if(health?.status!=='ok')throw Error('Local optimization engine health check failed');
  return state(await api('/v1/control'));
}
async function changeControl(api){
  const before=await readControl(api);
  if(before.locked)throw Error(before.reason);
  const wanted=!before.enabled;
  const written=state(await api('/v1/control/enabled','PUT',{enabled:wanted},{'X-ATOF-Control':'1'}));
  if(written.locked||written.enabled!==wanted)throw Error(written.locked?written.reason:'Optimization change was not confirmed');
  const confirmed=await readControl(api);
  if(confirmed.locked||confirmed.enabled!==wanted)throw Error(confirmed.locked?confirmed.reason:'Optimization state changed before confirmation; refresh and retry');
  return confirmed;
}
module.exports={state,readControl,changeControl};
