"""Compare explicitly selected imported host sessions or gateway usage records.

Operator confirms workload/configuration and quality; these confirmations do not
independently verify causality, complete journals, billing or native acceptance.
"""
import argparse
import json
import re
from .analytics import recorded_usage

def compare(off,on,*,matched=False,quality=False):
    if not matched or not quality:raise ValueError("Explicit matched workload and quality confirmation required")
    if off.get("usage_ref")==on.get("usage_ref") or off.get("source")!=on.get("source"):
        raise ValueError("Distinct records from the same source required")
    if off.get("models")!=on.get("models") or not off.get("models") or len(off["models"])!=1 or "unavailable" in off["models"]:
        raise ValueError("Same identified single model required")
    if any(r.get("unidentified_usage_records",0) for r in (off,on)):
        raise ValueError("Unidentified host usage records; cannot compare")
    def arm(r):
        keys=("input_tokens","output_tokens","model_calls")
        if any(type(r.get(k)) is not int or r[k]<0 for k in keys) or not r["model_calls"]:
            raise ValueError("Missing or invalid usage counts")
        cached=r.get("cache_read_tokens")
        if cached is not None and (type(cached) is not int or not 0<=cached<=r["input_tokens"]):
            raise ValueError("Invalid cache count")
        return {**{k:r[k] for k in keys},"cache_read_tokens":cached,
                "total_tokens":r["input_tokens"]+r["output_tokens"]}
    a,b=arm(off),arm(on)
    return {"source":off["source"],"model":off["models"][0],"off":a,"on":b,
            "input_token_difference":a["input_tokens"]-b["input_tokens"],
            "output_token_difference":a["output_tokens"]-b["output_tokens"],
            "total_token_difference":a["total_tokens"]-b["total_tokens"],
            "matched_workload_operator_confirmed":True,"quality_operator_confirmed":True,
            "cache_conditions_independently_verified":False,"provider_savings_verified":False,
            "caveat":"Recorded usage observations; journal completeness, cache conditions and billing not independently verified."}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--off",required=True);p.add_argument("--on",required=True)
    p.add_argument("--confirm-matched-workload",action="store_true")
    p.add_argument("--confirm-quality",action="store_true")
    a=p.parse_args(argv)
    if any(not re.fullmatch(r"[0-9a-f]{64}",v) for v in (a.off,a.on)):p.error("Use exact stored usage refs")
    rows={r["usage_ref"]:r for r in recorded_usage(200)}
    try:result=compare(rows[a.off],rows[a.on],matched=a.confirm_matched_workload,quality=a.confirm_quality)
    except (ValueError,KeyError) as exc:
        print("Comparison unavailable: "+str(exc));return 2
    print(json.dumps(result,indent=2));return 0
if __name__=="__main__":raise SystemExit(main())
