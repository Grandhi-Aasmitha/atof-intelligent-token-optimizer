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
async function changeControl(api,expected){
  const before=await readControl(api);
  if(before.locked)throw Error(before.reason);
  if(expected!==undefined&&before.enabled!==expected)throw Error('Optimization state changed; refresh and retry');
  const wanted=!before.enabled;
  const written=state(await api('/v1/control/enabled','PUT',{enabled:wanted},{'X-ATOF-Control':'1'}));
  if(written.locked||written.enabled!==wanted)throw Error(written.locked?written.reason:'Optimization change was not confirmed');
  const confirmed=await readControl(api);
  if(confirmed.locked||confirmed.enabled!==wanted)throw Error(confirmed.locked?confirmed.reason:'Optimization state changed before confirmation; refresh and retry');
  return confirmed;
}
function agentState(control,agent){
  const global=state(control), scoped=control?.agent_states?.[agent];
  if(global.label==='UNAVAILABLE'||!scoped||typeof scoped.local_enabled!=='boolean'||typeof scoped.effective_enabled!=='boolean')
    return {label:'UNAVAILABLE',enabled:null,locked:true,reason:'Scoped policy unavailable; update the runtime'};
  if(global.label!=='ON')return {...global,localEnabled:scoped.local_enabled,locked:true,reason:global.reason};
  if(scoped.effective_enabled!==scoped.local_enabled)return {label:'UNAVAILABLE',enabled:null,locked:true,reason:'Invalid scoped policy'};
  return {label:scoped.effective_enabled?'ON':'OFF',enabled:scoped.effective_enabled,localEnabled:scoped.local_enabled,locked:false,
    reason:'Agent policy only; configuration and model delivery verified separately'};
}
async function readAgentControl(api,agent){
  if((await api('/health'))?.status!=='ok')throw Error('Engine unavailable');
  return agentState(await api('/v1/control'),agent);
}
async function changeAgentControl(api,agent,expected){
  if(!['copilot','codex','claude'].includes(agent))throw Error('Unsupported agent');
  const before=await readAgentControl(api,agent);
  if(before.locked)throw Error(before.reason);
  if(expected!==undefined&&before.enabled!==expected)throw Error('Agent policy changed; refresh and retry');
  const wanted=!before.enabled;
  const written=agentState(await api('/v1/control/agents/'+agent,'PUT',{enabled:wanted},{'X-ATOF-Control':'1'}),agent);
  if(written.locked||written.enabled!==wanted)throw Error('Agent policy change not confirmed');
  const after=await readAgentControl(api,agent);
  if(after.locked||after.enabled!==wanted)throw Error('Agent policy changed before confirmation');
  return after;
}
module.exports={state,readControl,changeControl,agentState,readAgentControl,changeAgentControl};
