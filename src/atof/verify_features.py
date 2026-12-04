"""Offline feature audit for all 48 catalog entries; no native or provider claims.

Run in a dedicated process. Fixtures are synthetic and analytics use an
isolated temporary database. Runtime previews use simulated provider receipts.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from .readiness import readiness
from .verify_platform import verify as verify_text
from .verify_structured import verify as verify_structured
from .review_runtime import review
from .legacy.tokens import estimate_text
from .structured import StructuredRequest, Unit, complexity, optimize_structured
from .control import effective_request
from .delivery import choose
from .models import OptimizeRequest
from .service import optimize
from .analytics import record, history

def verify():
    text=verify_text(persist=False)
    structured=verify_structured()
    preview=review()
    results={}
    def add(fid,passed,scope):
        if fid in results:
            raise ValueError("Duplicate feature verification")
        results[fid]={"verification":"passed" if passed else "failed","verification_scope":scope}
    for row in text["results"]:
        add(row["feature"],row["passed"],"offline text fixture and OFF comparison")
    for row in structured["results"]:
        add(row["feature"],row["passed"],"caller-owned typed candidate and OFF comparison")
    for row in preview["results"]:
        if row["feature"] not in results:
            add(row["feature"],row["passed"],row["scope"]+"; offline preview")
    raw="heartbeat ok\n"*150+"RuntimeError: database unavailable"
    req=OptimizeRequest(task="Diagnose error",error_output=raw)
    with patch("atof.control.snapshot",return_value={"available":True,"settings":{"enabled":False}}):
        off,policy=effective_request(req)
    with patch("atof.control.snapshot",return_value={"available":False,"settings":{"enabled":True}}):
        unavailable,unavailable_policy=effective_request(req)
    add("governance.policy",not off.optimization_enabled and policy=="disabled"
        and not unavailable.optimization_enabled and unavailable_policy=="settings_unavailable","global OFF and fail-closed policy")
    add("governance.token_counting",estimate_text(raw)>estimate_text("RuntimeError: database unavailable")>0
        and estimate_text(raw)==estimate_text(raw),"deterministic local estimate")
    units=[Unit(id="required",text="Current evidence")]
    add("intelligent.task_complexity",complexity("Explain",units,20)=="small"
        and complexity("Explain",units,3000)=="medium" and complexity("Explain",units,17000)=="large",
        "size heuristic, not semantic difficulty")
    growth=optimize_structured(StructuredRequest(task="Explain",kind="state",items=units,
        authorized=True,previous_estimate=3),persist=False,diagnostic=True)
    add("advanced.context_growth",growth["context_growth"]==growth["before"]-3,"caller-supplied prior estimate")
    good=choose(raw,"RuntimeError: database unavailable",eligible=True,fidelity="passed",
        features=["coding.error_context"],enabled=True)
    bad=choose(raw,"RuntimeError: database unavailable",eligible=True,fidelity="rejected",
        features=["coding.error_context"],enabled=True)
    add("advanced.fidelity",good.accepted and not bad.accepted and bad.payload==raw,
        "delivery guard and rejected-fidelity fallback; not semantic proof")
    with TemporaryDirectory() as directory:
        with patch("atof.analytics.db_path",return_value=Path(directory)/"audit.sqlite3"):
            response=optimize(req,source_kind="synthetic_test",record_metrics=False)
            stored=record(response)
            rows=history()["records"]
            add("governance.analytics",stored and len(rows)==1 and rows[0]["request_id"]==response.report.request_id
                and rows[0]["reduction_estimate"]>0 and raw not in json.dumps(rows) and "heartbeat ok" not in json.dumps(rows)
                and rows[0]["provider_tokens_saved"] is None,"isolated metadata-only analytics")
    add("governance.evaluation",all(r["verification"]=="passed" for r in results.values())
        and preview["passed"]==preview["total"],"offline fixture suite and simulated runtime review")
    inventory=readiness()
    rows=[]
    for row in inventory["features"]:
        fid=row["id"]
        checked=results.get(fid,{"verification":"blocked","verification_scope":row["scope"]})
        rows.append({**row,**checked})
    unknown=set(results)-{r["id"] for r in rows}
    if unknown:raise ValueError("Verification not mapped to catalog")
    counts={k:sum(r["verification"]==k for r in rows) for k in ("passed","failed","blocked")}
    return {"schema":"atof-feature-audit/1","total":len(rows),"readiness_counts":inventory["counts"],
            "verification_counts":counts,"features":rows,"native_copilot_verified":False,
            "provider_savings_verified":False,"mode":"offline_fixtures_and_runtime_previews"}

def main():
    result=verify()
    print(json.dumps(result,indent=2))
    return 0 if result["verification_counts"]["failed"]==0 and result["total"]==48 else 1

if __name__=="__main__":raise SystemExit(main())
