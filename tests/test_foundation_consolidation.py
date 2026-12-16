import json
import pytest
from atof.foundation import status
from atof.models import OptimizeRequest
from atof.service import optimize
from atof.delivery import finalize
from atof.universal import ExistingEngine
from atof.native_runtime import NativeEvent, process
from atof.application import ApplicationRequest, prepare
from atof.control import set_enabled
from atof.analytics import history
from atof.legacy.tokens import estimate_text

RAW = "heartbeat ok\n"*150 + "RuntimeError: database unavailable"
TASK = "Analyze error diagnostics"

@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"metrics.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","1")

def test_inventory_preserves_catalog():
    s=status()
    assert s["passed"] and s["feature_total"]==48
    assert s["feature_counts"]=={"text_engine":7,"structured_candidate":14,"control":7,"runtime_required":20}
    assert not s["live_copilot_verified"] and not s["provider_savings_verified"]
    assert len(s["engine_ids"])==7

@pytest.mark.parametrize("reason",["policy_disabled","fidelity_not_passed","wire_not_smaller","adapter_not_eligible"])
def test_finalization_rejected_has_no_savings(reason):
    r=optimize(OptimizeRequest(task=TASK,error_output=RAW),record_metrics=False)
    assert r.optimized_context and r.report.executed_features
    candidate=r.optimized_context
    if reason=="fidelity_not_passed":r.report.fidelity_status="rejected"
    if reason=="wire_not_smaller":candidate=RAW
    gate=finalize(r,RAW,candidate,eligible=reason!="adapter_not_eligible",
                  enabled=reason!="policy_disabled",accepted_status="payload_returned_to_client",
                  rejected_status="observed_only")
    assert gate.reason==reason and gate.payload==RAW and gate.before==gate.after
    assert r.optimized_context is None and not r.report.executed_features
    assert r.report.estimated_reduction_tokens is None and r.report.optimized_estimated_tokens is None
    assert r.report.delivery_status=="observed_only"
    assert any(d.reason==reason for d in r.report.decisions)

def test_finalization_recounts_actual_wire_and_preserves_evidence_representation():
    r=optimize(OptimizeRequest(task=TASK,error_output=RAW),record_metrics=False)
    candidate=r.optimized_context
    prefix="Fixed task and protected header\n"
    gate=finalize(r,prefix+RAW,prefix+candidate,eligible=True,enabled=True,
                  accepted_status="owned_payload_prepared",rejected_status="owned_payload_prepared",
                  retained_context=candidate)
    assert gate.accepted and r.optimized_context==candidate
    assert r.report.original_estimated_tokens==estimate_text(prefix+RAW)
    assert r.report.optimized_estimated_tokens==estimate_text(gate.payload)
    assert r.report.estimated_reduction_tokens==gate.before-gate.after

def test_shared_engine_path_matrix_and_off():
    req=OptimizeRequest(task=TASK,error_output=RAW)
    native=NativeEvent(event="postToolUse",session_ref="a"*64,workspace_ref="b"*64,
                       tool="powershell",result=RAW,successful=True)
    app=ApplicationRequest(task=TASK,evidence=req,authorized=True)
    mcp=ExistingEngine().optimize(TASK,"error_output",[{"path":"app.log","content":RAW}])
    hook=process(native)
    prepared=prepare(app)
    assert mcp["accepted"] and mcp["features"]==["coding.error_context"]
    assert hook["reason"]=="replacement_prepared"
    assert prepared.result.report.executed_features==["coding.error_context"]
    assert all("RuntimeError: database unavailable" in s for s in (
        mcp["text"],hook["hook_output"]["modifiedResult"]["textResultForLlm"],prepared.evidence))
    rows=history()["records"]
    assert len(rows)==3 and all(r["reduction_estimate"]>0 for r in rows)
    assert RAW not in json.dumps(rows) and "heartbeat ok" not in json.dumps(rows)
    set_enabled(False)
    assert ExistingEngine().optimize(TASK,"error_output",[{"path":"app.log","content":RAW}]) is None
    assert process(native)["hook_output"]=={}
    off=prepare(app)
    assert off.evidence==RAW and not off.result.report.executed_features
