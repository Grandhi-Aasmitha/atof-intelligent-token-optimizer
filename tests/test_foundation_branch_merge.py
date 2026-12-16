import importlib
from fastapi.testclient import TestClient

def test_grouped_imports_are_canonical():
    pairs={
        "core.models":"models","core.service":"service","core.registry":"registry",
        "core.legacy.tokens":"legacy.tokens","optimizers.delivery":"delivery",
        "optimizers.engines.registry":"engines.registry","optimizers.native_runtime":"native_runtime",
        "integrations.universal":"universal","integrations.universal_onboard":"universal_onboard",
        "integrations.universal_security":"universal_security","authentication.control":"control",
        "telemetry.analytics":"analytics","mcp.mcp_server":"mcp_server","api.api":"api",
    }
    for grouped,original in pairs.items():
        assert importlib.import_module("atof."+grouped) is importlib.import_module("atof."+original)

def test_no_reduction_exposes_diagnostics_without_applied_features(tmp_path,monkeypatch):
    from atof.api import app
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"metrics.db"))
    r=TestClient(app).post("/v1/optimize",json={"task":"Review","feature_override":"future.not_implemented","context":"data"}).json()["report"]
    assert r["executed_features"]==[] and r["decisions"]==[]
    assert r["diagnostic_decisions"]
    assert all(d["status"]!="executed" for d in r["diagnostic_decisions"])
    assert r["estimated_reduction_tokens"] is None

def test_observation_keeps_reducing_candidate_visible(monkeypatch):
    from atof import feature_state as fs
    candidate={"request_id":"candidate","source_kind":"agent_tool","delivery_status":"payload_returned_to_client","reduction_estimate":25,"after_estimate":100,"agent":"copilot","features":[]}
    observed={"request_id":"observed","source_kind":"agent_tool","delivery_status":"observed_only","native_event":"sessionEnd","native_reason":"lifecycle_observed","agent":"copilot","features":[]}
    synthetic={**candidate,"request_id":"test","source_kind":"developer_test"}
    monkeypatch.setattr(fs,"history",lambda limit:{"enabled":True,"records":[observed,synthetic,candidate]})
    result=fs.state()
    assert result["latest"]["request_id"]=="observed"
    assert result["selected"]["request_id"]=="candidate"
    assert fs.state("observed")["selected"]["request_id"]=="observed"
    monkeypatch.setattr(fs,"history",lambda limit:{"enabled":True,"records":[observed,synthetic]})
    assert fs.state()["selected"]["request_id"]=="observed"
