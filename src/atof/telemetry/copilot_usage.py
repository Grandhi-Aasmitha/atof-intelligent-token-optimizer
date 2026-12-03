"""Explicit local Copilot journal import, adapted from consolidated ATOF (MIT).

No automatic discovery, no journal contents copied into analytics.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from .analytics import record_usage

_COUNTS=("inputTokens","outputTokens","cacheReadTokens","cacheWriteTokens")

def digest(value):return hashlib.sha256(value.encode("utf-8")).hexdigest()

def import_usage(paths,session_id,workspace=None):
    if not paths or not session_id:raise ValueError("Explicit journals and source session ID required")
    calls={};unidentified=0
    for source in paths:
        with Path(source).open(encoding="utf-8") as stream:
            for number,line in enumerate(stream,1):
                if not line.strip():continue
                event=json.loads(line)
                if not isinstance(event,dict) or event.get("type")!="session.usage_record":continue
                data=event.get("data")
                usage=data.get("usage") if isinstance(data,dict) else None
                account=usage.get("accounting") if isinstance(usage,dict) else None
                if not isinstance(account,dict) or account.get("sourceSessionId")!=session_id:continue
                identity=account.get("usageId") or usage.get("apiCallId")
                if not isinstance(identity,str) or not identity:
                    unidentified+=1;continue
                counts={}
                for key in _COUNTS:
                    value=usage.get(key)
                    if key.startswith("cache") and (value is None or usage.get("cacheDetailsReported") is not True):counts[key]=None
                    elif type(value) is not int or not 0<=value<=50_000_000:raise ValueError("Invalid host token count: "+key)
                    else:counts[key]=value
                model=usage.get("model")
                row={**counts,"model":model if isinstance(model,str) and len(model)<=128 else "unavailable"}
                if identity in calls and calls[identity]!=row:raise ValueError("Conflicting duplicate host accounting ID")
                calls[identity]=row
    if not calls:raise ValueError("No identified usage records for this source session")
    missing_cache=sum(any(r[k] is None for k in _COUNTS[2:]) for r in calls.values())
    ref=digest(session_id)
    if workspace is not None:
        root=Path(workspace).resolve(strict=True)
        if not root.is_dir():raise ValueError("Workspace must be a directory")
        ref=digest(digest(os.path.normcase(str(root)))+":"+session_id)
    return {"session_ref":ref,"origin":"local_host_journal_not_independently_provider_attested",
        "models":sorted({r["model"] for r in calls.values()}),"model_calls":len(calls),
        "input_tokens":sum(r["inputTokens"] for r in calls.values()),
        "output_tokens":sum(r["outputTokens"] for r in calls.values()),
        "cache_read_tokens":None if missing_cache else sum(r["cacheReadTokens"] for r in calls.values()),
        "cache_write_tokens":None if missing_cache else sum(r["cacheWriteTokens"] for r in calls.values()),
        "missing_cache_calls":missing_cache,"unidentified_usage_records":unidentified,
        "recorded_fields_complete":not unidentified and not missing_cache,
        "journal_completeness_verified":False,"verified_provider_savings":False}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--journal",type=Path,action="append",required=True)
    p.add_argument("--session",required=True)
    p.add_argument("--workspace",type=Path)
    p.add_argument("--record",action="store_true",help="Save counts only in enabled local analytics")
    a=p.parse_args(argv)
    try:
        result=import_usage(a.journal,a.session,a.workspace)
        if a.record:result["stored"]=record_usage(result["session_ref"],"copilot_host_journal",result)
        print(json.dumps(result,indent=2))
        return 0
    except (OSError,ValueError):
        print("Usage import failed: check approved journal path, JSON and source session ID.")
        return 2

if __name__=="__main__":raise SystemExit(main())
