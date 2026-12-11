'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {makeReport,dispatch,synthetic}=require('../console-validation');
const {task,text}=synthetic();
const original=JSON.stringify({task,evidence:text});
const optimized=JSON.stringify({task,evidence:'RuntimeError: synthetic connection failed; retry limit=3'});
function result(prompt=optimized,policy='enabled'){
 return {adapter_id:'vscode_copilot_model',prompt,original_prompt_estimate:200,prepared_prompt_estimate:prompt===original?200:20,prompt_estimated_reduction:prompt===original?0:180,report:{agent:'copilot',request_id:'synthetic-request',delivery_status:'owned_payload_prepared',control_policy:policy,fidelity_status:'passed',executed_features:prompt===original?[]:['coding.error_context']}};
}
const makeMessage=content=>({content});
function model(counts,seen,fail=false){let i=0;return {id:'fixture-model',countTokens:async()=>counts[i++],sendRequest:async(messages)=>{seen.push(messages);if(fail)throw Error('rejected');return {text:(async function*(){yield 'connection failed; retry limit=3'})()}}}}
test('local-only output does not claim dispatch, real counts or provider savings',()=>{
 const r=makeReport({task,text,prepared:optimized,result:result(),showSynthetic:true});
 assert.equal(r.original_prompt,original);assert.equal(r.optimized_prompt,optimized);
 assert.equal(r.atof_status,'ON');
 assert.equal(r.original_token_count,null);assert.equal(r.optimized_prompt_sent_to_model_api,false);
 assert.deepEqual(r.executed_features,['coding.error_context']);assert.deepEqual(r.features_applied_to_confirmed_dispatch,[]);
 assert.equal(r.provider_savings_verified,false);
});
test('exact optimized payload is sent once and response confirms owned API dispatch',async()=>{
 const seen=[],reports=[],receipts=[];
 const answer=await dispatch({model:model([200,20],seen),makeMessage,task,text,result:result(),emit:r=>reports.push(r),receipt:async v=>receipts.push(v),showSynthetic:true});
 assert.match(answer,/retry limit=3/);assert.deepEqual(seen,[[{content:optimized}]]);
 assert.deepEqual(receipts,['model_response_returned']);assert.equal(reports.length,1);
 assert.equal(reports[0].optimized_prompt_sent_to_model_api,true);
 assert.equal(reports[0].sent_message_tokens_saved,180);assert.equal(reports[0].sent_message_optimization_percentage,90);
 assert.deepEqual(reports[0].features_applied_to_confirmed_dispatch,['coding.error_context']);
 assert.equal(reports[0].provider_savings_verified,false);
});
test('OFF sends original and reports zero savings and no applied features',async()=>{
 const seen=[],reports=[];
 await dispatch({model:model([200,200],seen),makeMessage,task,text,result:result(original,'disabled'),emit:r=>reports.push(r)});
 assert.equal(reports[0].atof_status,'OFF');
 assert.deepEqual(seen,[[{content:original}]]);assert.equal(reports[0].sent_message_tokens_saved,0);
 assert.deepEqual(reports[0].features_applied_to_confirmed_dispatch,[]);assert.equal(reports[0].optimized_prompt_sent_to_model_api,false);
 assert.match(reports[0].original_prompt,/not logged/);
});
test('non-reducing model count sends original and does not mark optimized receipt',async()=>{
 const seen=[],reports=[],receipts=[];
 await dispatch({model:model([20,21],seen),makeMessage,task,text,result:result(),emit:r=>reports.push(r),receipt:async v=>receipts.push(v)});
 assert.deepEqual(seen,[[{content:original}]]);assert.equal(reports[0].sent_message_tokens_saved,0);
 assert.deepEqual(receipts,['submission_unconfirmed']);assert.deepEqual(reports[0].features_applied_to_confirmed_dispatch,[]);
});
test('failure never claims confirmation, cancellation never sends, no provider claims',async()=>{
 const seen=[],reports=[],receipts=[];
 await assert.rejects(dispatch({model:model([200,20],seen,true),makeMessage,task,text,result:result(),emit:r=>reports.push(r),receipt:async v=>receipts.push(v)}),/rejected/);
 assert.equal(seen.length,1);assert.deepEqual(receipts,['submission_unconfirmed']);
 assert.equal(reports[0].optimized_prompt_sent_to_model_api,false);
 assert.equal(reports[0].sent_message_tokens_saved,null);
 await dispatch({model:model([200,20],seen),makeMessage,task,text,result:result(),token:{isCancellationRequested:true},emit:r=>reports.push(r)});
 assert.equal(seen.length,1);assert.equal(reports[1].dispatch_status,'not_attempted');
});

test('OFF preserves canonical original when server JSON formatting differs',async()=>{
 const seen=[],reports=[];
 const r=result(original,'disabled');
 r.prompt=JSON.stringify({evidence:text,task},null,2);
 await dispatch({model:model([200,200],seen),makeMessage,task,text,result:r,emit:v=>reports.push(v)});
 assert.deepEqual(seen,[[{content:original}]]);assert.equal(reports[0].selected_payload,'original');
 assert.equal(reports[0].optimized_prompt_sent_to_model_api,false);
});
test('explicit original-only bypass never manufactures engine estimates or receipt',async()=>{
 const seen=[],reports=[];
 await dispatch({model:model([200,200],seen),makeMessage,task,text,result:null,emit:v=>reports.push(v)});
 assert.deepEqual(seen,[[{content:original}]]);assert.equal(reports[0].original_engine_estimate,null);
 assert.equal(reports[0].policy,'unavailable');assert.equal(reports[0].sent_message_tokens_saved,0);
});

test('OFF selected after preparation sends unchanged original, not stale optimized content',async()=>{
 const seen=[],reports=[],receipts=[];
 await dispatch({model:model([200,20],seen),makeMessage,task,text,result:result(),readPolicy:async()=>({label:'OFF'}),emit:r=>reports.push(r),receipt:async v=>receipts.push(v)});
 assert.deepEqual(seen,[[{content:original}]]);assert.equal(reports[0].atof_status,'OFF');assert.equal(reports[0].sent_message_tokens_saved,0);
 assert.deepEqual(reports[0].features_applied_to_confirmed_dispatch,[]);assert.deepEqual(receipts,['submission_unconfirmed']);
});
test('unavailable effective policy prevents optimized dispatch',async()=>{
 const seen=[],reports=[];
 await dispatch({model:model([200,20],seen),makeMessage,task,text,result:result(),readPolicy:async()=>{throw Error('offline')},emit:r=>reports.push(r)});
 assert.deepEqual(seen,[[{content:original}]]);assert.equal(reports[0].atof_status,'UNAVAILABLE');assert.equal(reports[0].optimized_prompt_sent_to_model_api,false);
});
