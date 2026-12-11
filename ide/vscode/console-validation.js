'use strict';
// This report deliberately distinguishes selected-message counts, engine estimates,
// dispatch acknowledgement and independent provider usage. No prompt text by default.
const {acceptPrepared,compareInput,sendOne}=require('./owned');
const synthetic=()=>({
  task:'Analyze the synthetic error log. Identify the exception and retry limit. Return only the root cause and retry limit. Do not modify any files.',
  text:'heartbeat OK\n'.repeat(100)+'RuntimeError: synthetic connection failed; retry limit=3\n'+'heartbeat OK\n'.repeat(100)
});
const goodCount=v=>Number.isSafeInteger(v)&&v>=0;
const features=report=>Array.isArray(report?.executed_features)?[...new Set(report.executed_features.filter(v=>typeof v==='string'&&/^[a-z0-9_.-]{1,100}$/i.test(v)))]:[];
function canonicalPrepared(result,task,text){
  if(!result)return JSON.stringify({task,evidence:text});
  const parsed=JSON.parse(acceptPrepared(result,task,text));
  return JSON.stringify({task:parsed.task,evidence:parsed.evidence});
}
function makeReport({task,text,prepared,result,counts,agent='copilot',model=null,dispatch='not_attempted',showSynthetic=false,selected=prepared,dispatchPolicy=null}){
  const original=JSON.stringify({task,evidence:text});
  const changed=prepared!==original;
  const sent=dispatch==='model_response_returned';
  const countValid=goodCount(counts?.before)&&goodCount(counts?.after)&&counts.difference===counts.before-counts.after;
  const estimateValid=goodCount(result?.original_prompt_estimate)&&goodCount(result?.prepared_prompt_estimate)&&
    result.original_prompt_estimate-result.prepared_prompt_estimate===result.prompt_estimated_reduction;
  const atofStatus=dispatchPolicy?.label||(result?.report?.control_policy==='enabled'?'ON':
    ['disabled','request_disabled'].includes(result?.report?.control_policy)?'OFF':'UNAVAILABLE');
  const before=countValid?counts.before:null, after=countValid?counts.after:null;
  const actualSelected=selected===original?before:selected===prepared?after:null;
  const applied=changed&&result?.report?.control_policy==='enabled'&&result.report.fidelity_status==='passed'?features(result.report):[];
  return {
    schema:'atof-console-validation/1',atof_status:atofStatus,agent,model,request_id:result?.report?.request_id||null,
    policy:result?.report?.control_policy||'unavailable',dispatch_policy:dispatchPolicy?.label||'not_checked',dispatch_policy_reason:dispatchPolicy?.reason||null,
    original_prompt:showSynthetic?original:'[not logged: use the synthetic validation command]',
    optimized_prompt:showSynthetic?prepared:'[not logged: use the synthetic validation command]',
    count_source:countValid?'selected_model_message_tokenizer':'unavailable',
    original_token_count:before,optimized_token_count:after,
    candidate_tokens_saved:countValid?before-after:null,
    candidate_optimization_percentage:countValid&&before>0?Math.round((before-after)*10000/before)/100:null,
    original_engine_estimate:estimateValid?result.original_prompt_estimate:null,
    optimized_engine_estimate:estimateValid?result.prepared_prompt_estimate:null,
    executed_features:applied, // candidate execution; not automatically delivery
    selected_payload: selected===original?'original':'optimized',
    dispatch_status:dispatch,
    optimized_prompt_sent_to_model_api:sent&&changed&&selected===prepared,
    sent_message_token_count:sent?actualSelected:null,
    sent_message_tokens_saved:sent&&countValid&&actualSelected!==null?before-actualSelected:null,
    sent_message_optimization_percentage:sent&&countValid&&before>0&&actualSelected!==null?Math.round((before-actualSelected)*10000/before)/100:null,
    features_applied_to_confirmed_dispatch:sent&&changed&&selected===prepared?applied:[],
    fidelity:result?.report?.fidelity_status||'unavailable',
    provider_input_tokens:null,provider_output_tokens:null,provider_savings_verified:false,
    model_consumption_independently_verified:false,
    note:'Counts, when available, cover only the explicit user message. A successful response confirms the owned model API request, not independent provider accounting.'
  };
}
// Only send exactly the validated payload once. A known non-reducing message
// falls back to the unchanged original; no automatic retry of a failed call.
async function dispatch({model,makeMessage,task,text,result,token,emit=()=>{},receipt=async()=>{},readPolicy=null,showSynthetic=false}){
  const prepared=canonicalPrepared(result,task,text);
  const original=JSON.stringify({task,evidence:text});
  let counts=null,selected=prepared;
  let status='not_attempted',dispatchPolicy=null;
  const finish=()=>emit(makeReport({task,text,prepared,result,counts,agent:'copilot',model:model.id||model.name||null,dispatch:status,selected,showSynthetic,dispatchPolicy}));
  try{
    counts=await compareInput(model,makeMessage,task,text,prepared,token);
    if(token?.isCancellationRequested){finish();return null;}
    if(counts&&counts.after>=counts.before&&prepared!==original)selected=original;
    // The user can turn OFF during model token counting. Recheck just before
    // dispatch; a failed read also prevents the prepared candidate being used.
    if(readPolicy){
      try{dispatchPolicy=await readPolicy();}catch(_){dispatchPolicy={label:'UNAVAILABLE',reason:'Effective policy could not be rechecked'};}
      if(dispatchPolicy?.label!=='ON')selected=original;
    }
    if(token?.isCancellationRequested){finish();return null;}
    status='submission_unconfirmed';
    const answer=await sendOne(model,makeMessage(selected),token);
    if(answer===null){await receipt('submission_unconfirmed');finish();return null;}
    status='model_response_returned';
    // The original candidate receipt must never claim delivery when a token
    // count gate caused us to send the original instead.
    await receipt(selected===prepared?'model_response_returned':'submission_unconfirmed');
    finish();return answer;
  }catch(error){await receipt('submission_unconfirmed');finish();throw error;}
}
module.exports={synthetic,canonicalPrepared,makeReport,dispatch};
