'use strict';
const $=id=>document.getElementById(id);
let busy=false, available=false, controlBusy=false;
const browserHeaders={'Content-Type':'application/json','X-ATOF-Browser':'1'};
function effective(s){return s?.available===true&&typeof s.settings?.enabled==='boolean'&&!(s.enterprise_policy?.managed===true&&s.enterprise_policy.enabled!==true)?s.settings.enabled:null;}
async function getControl(){const r=await fetch('/v1/control',{cache:'no-store'});if(!r.ok)throw Error('Control unavailable');return r.json();}
async function readPolicy(){try{const s=await getControl(),on=effective(s);$('policy').textContent=on===null?'ATOF unavailable or blocked':'ATOF '+(on?'ON':'OFF');$('toggle').textContent=on===null?'Unavailable':'Turn ATOF '+(on?'OFF':'ON');$('toggle').disabled=on===null||controlBusy;}catch(_){$('policy').textContent='Local control unavailable';$('toggle').disabled=true;}}
$('toggle').addEventListener('click',async()=>{if(controlBusy)return;controlBusy=true;$('toggle').disabled=true;try{const before=effective(await getControl());if(before===null)throw Error('Blocked');const r=await fetch('/v1/control/enabled',{method:'PUT',headers:{'Content-Type':'application/json','X-ATOF-Control':'1'},body:JSON.stringify({enabled:!before})});if(!r.ok||effective(await r.json())!==!before||effective(await getControl())!==!before)throw Error('Change unconfirmed');}catch(_){$('previewReport').textContent='Policy change not confirmed. No retry.';}finally{controlBusy=false;await readPolicy();}});
$('preview').addEventListener('click',async()=>{$('preview').disabled=true;try{const r=await fetch('/v1/browser/preview',{method:'POST',headers:browserHeaders,body:'{}'});if(!r.ok)throw Error('Preview blocked');const d=await r.json();$('previewReport').textContent=JSON.stringify(d,null,2);console.info('ATOF local preview',d);}catch(_){$('previewReport').textContent='Local preview unavailable.';}finally{$('preview').disabled=false;await readPolicy();}});
function enable(){
 for(const id of ['provider','task','context','consent','send'])$(id).disabled=busy||!available;
}
async function config(){
 try{
  const response=await fetch('/v1/browser/status',{cache:'no-store'});
  if(!response.ok)throw Error('Unavailable');
  const state=await response.json();
  $('provider').replaceChildren();
  for(const p of state.providers){
   const option=document.createElement('option');option.value=p.provider;
   option.textContent=(p.provider==='openai'?'OpenAI API':'Gemini API')+' — '+p.model;
   $('provider').append(option);
  }
  available=state.enabled&&state.providers.length>0;
  $('status').textContent=available?'Approved API client configured. Shared ATOF ON/OFF policy applies.':'Browser AI client disabled or no approved model configured. See Phase 9 setup guide.';
 }catch(_){available=false;$('status').textContent='Local service unavailable.'}
 enable();
}
$('ask').addEventListener('submit',async event=>{
 event.preventDefault();
 if(busy||!available||!$('consent').checked||!$('task').value.trim())return;
 const payload={provider:$('provider').value,task:$('task').value,evidence:$('context').value,consent:true};
 busy=true;enable();$('answer').textContent='Request submitted…';$('report').textContent='';
 try{
  const response=await fetch('/v1/browser/ask',{method:'POST',cache:'no-store',
   headers:{'Content-Type':'application/json','X-ATOF-Browser':'1'},body:JSON.stringify(payload)});
  if(!response.ok)throw Error('Request rejected');
  const data=await response.json();
  if(!data.sender_returned||typeof data.answer!=='string')throw Error('Submission not confirmed');
  $('answer').textContent=data.answer;
  const report={policy:data.report.control_policy,original_prompt_estimate:data.original_prompt_estimate,
   submitted_prompt_estimate:data.prepared_prompt_estimate,estimated_tokens_saved:data.original_prompt_estimate-data.prepared_prompt_estimate,
   executed_features:data.report.executed_features,fidelity_status:data.report.fidelity_status,
   optimized_payload_submitted:data.optimized_payload_submitted,requested_model:data.requested_model,
   provider_usage:data.provider_usage,provider_savings_verified:false};
  $('report').textContent=JSON.stringify(report,null,2);
  console.info('ATOF browser validation',report);
 }catch(_){$('answer').textContent='Request not confirmed. No automatic retry. Check approved API access and the local report before retrying.'}
 finally{busy=false;$('consent').checked=false;enable();}
});
config();readPolicy();setInterval(readPolicy,10000);
