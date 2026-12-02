'use strict';
// Pure formatting: no inferred quotas or savings when no candidate exists.
const count=value=>Number.isSafeInteger(value)&&value>=0?value.toLocaleString('en-US'):'—';
const percent=value=>typeof value==='number'&&Number.isFinite(value)&&value>=0&&value<=100?value.toFixed(1)+'%':'—';
function summary(data){
  const valid=data?.measurement==='retained_universal_mcp_context_estimate';
  const windows=valid?data.windows:{};
  const latest=valid?data.latest:null;
  return {five:count(windows?.five_hours?.saved),week:count(windows?.seven_days?.saved),
    latest:latest?count(latest.before)+' → '+count(latest.after):'—',
    reduction:percent(latest?.reduction_pct),
    retained:valid?count(data.retained_events):'—',
    available:valid};
}
module.exports={summary};
