'use strict';
// Pure formatting: no inferred quotas or savings when no candidate exists.
const count=value=>Number.isSafeInteger(value)&&value>=0?value.toLocaleString('en-US'):'—';
const percent=value=>typeof value==='number'&&Number.isFinite(value)&&value>=0&&value<=100?value.toFixed(1)+'%':'—';
function universalSummary(data){
  const valid=data?.measurement==='retained_universal_mcp_context_estimate';
  const windows=valid?data.windows:{};
  const latest=valid?data.latest:null;
  return {five:count(windows?.five_hours?.saved),week:count(windows?.seven_days?.saved),
    day:count(windows?.one_day?.saved),month:count(windows?.thirty_days?.saved),
    latest:latest?count(latest.before)+' → '+count(latest.after):'—',
    reduction:percent(latest?.reduction_pct),
    retained:valid?count(data.retained_events):'—',
    available:valid,note:valid?'Retained MCP estimates only (up to 2,000 activity events); totals may be partial. Provider savings unverified.':'Recorded estimates unavailable.'};
}


function historySummary(state,now=Date.now()){
  if(!state?.service?.analytics_enabled||!Array.isArray(state.history)){
    return {five:'—',week:'—',latest:'—',reduction:'—',note:'Recorded estimates unavailable.'};
  }
  const records=state.history.filter(r=>r.agent==='copilot'&&['agent_tool','owned_adapter','structured_api'].includes(r.source_kind));
  const candidates=records.filter(r=>r.delivery_status!=='observed_only'&&Number.isSafeInteger(r.reduction_estimate)&&r.reduction_estimate>0&&Number.isSafeInteger(r.before_estimate)&&Number.isSafeInteger(r.after_estimate)&&r.after_estimate>=0&&r.before_estimate-r.after_estimate===r.reduction_estimate);
  const latest=records[0]?.native_event&&records[0].delivery_status==='observed_only'?candidates[0]:records[0];
  const validTime=candidates.every(r=>Number.isFinite(Date.parse(r.timestamp_utc)));
  const complete=state.history.length<200&&validTime;
  const windowTotal=hours=>{
    if(!complete)return '—';
    const values=candidates.filter(r=>{const t=Date.parse(r.timestamp_utc);return t<=now&&t>=now-hours*60*60*1000});
    return values.length?count(values.reduce((sum,r)=>sum+r.reduction_estimate,0)):'—';
  };
  const pct=latest?.reduction_pct;
  return {five:windowTotal(5),week:windowTotal(24*7),
    latest:latest&&latest.after_estimate!=null?count(latest.before_estimate)+' → '+count(latest.after_estimate):'—',
    reduction:typeof pct==='number'&&Number.isFinite(pct)&&pct>=0&&pct<=100?pct.toLocaleString('en-US')+'%':'—',
    note:complete?'Recorded context estimates; host acceptance and provider savings unverified.':'Time-window totals unavailable: retained history may be incomplete.'};
}


function summary(data,now=Date.now()){
  return data?.measurement==='retained_universal_mcp_context_estimate'?universalSummary(data):historySummary(data,now);
}

// A compact view of the common MCP measurement. Never mix other histories,
// infer provider billing, or convert missing/invalid observations into zero.
function compactUsage(data){
  const base=universalSummary(data);
  const latest=base.available?data.latest:null;
  const valid=Number.isSafeInteger(latest?.before)&&latest.before>=0&&
    Number.isSafeInteger(latest?.after)&&latest.after>=0&&latest.after<=latest.before;
  const before=valid?latest.before:null,after=valid?latest.after:null;
  const saved=valid?before-after:null;
  const pct=valid&&before>0?saved/before*100:null;
  return {...base,before:count(before),after:count(after),saved:count(saved),
    latest:valid?count(before)+' → '+count(after):'—',reduction:percent(pct),
    progress:pct===null?'—':'█'.repeat(Math.round(pct/10))+'░'.repeat(10-Math.round(pct/10))};
}
module.exports={summary,compactUsage};

