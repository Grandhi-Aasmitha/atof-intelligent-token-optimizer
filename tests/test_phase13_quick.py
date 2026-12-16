import json
import pytest
from fastapi.testclient import TestClient
from atof.api import app
from atof.quick_verify import journal_comparison
from atof.phase13_verify import run

def journal(session, input_count, output_count):
    return json.dumps({"type":"session.usage_record","data":{"usage":{
        "model":"fixture-model","inputTokens":input_count,"outputTokens":output_count,
        "accounting":{"sourceSessionId":session,"usageId":"call1"}}}})

def test_quick_local_isolation(tmp_path, monkeypatch):
    from atof.control import set_enabled, snapshot
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"analytics.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","1")
    set_enabled(False)
    r = run()
    assert r["status"] == "PASS_LOCAL"
    assert r["total_features"] == 48 and r["features"]["failed"] == 0
    assert len(r["matched_trials"]) == 5 and all(t["passed"] for t in r["matched_trials"])
    assert r["levels"]["3"] == "NOT_VERIFIED_LIVE" and r["levels"]["4"] == "NOT_VERIFIED_PROVIDER"
    assert r["model_calls"] == 0 and r["actual_provider_tokens_saved"] is None
    assert snapshot()["settings"]["enabled"] is False
    assert not (tmp_path/"analytics.db").exists()

def test_journal_comparison_and_boundaries():
    a,b=journal("off",100,20),journal("on",60,20)
    r=journal_comparison(a,b,matched=True,quality=True)
    assert r["total_token_difference"] == 40
    assert r["off"]["cache_read_tokens"] is None and not r["provider_savings_verified"]
    for x,y in ((a,a),(a,a+"\n"+b),("{}",b)):
        with pytest.raises(ValueError):
            journal_comparison(x,y,matched=True,quality=True)
    c=TestClient(app,base_url="http://127.0.0.1:8080")
    data={"off":a,"on":b,"matched":True,"quality":True}
    assert c.post("/v1/verification/compare-journals",json=data).status_code==403
    h={"X-ATOF-Control":"1"}
    assert c.post("/v1/verification/compare-journals",headers=h,json=data).json()["total_token_difference"]==40
    assert c.post("/v1/verification/compare-journals",headers=h,json={**data,"matched":False}).status_code==422
    assert c.get("/v1/verification/live-status").status_code==200
    assert "Verify ATOF (Phase 13)" in c.get("/dashboard").text
    assert all(label in c.get("/dashboard").text for label in
               ("Overview","Agent Connections","Live Optimization","Feature Analytics","History","Verification Center"))

def test_quick_verification_error_includes_diagnostic(monkeypatch):
    from atof import quick_verify
    monkeypatch.setattr(
        quick_verify, "automated",
        lambda: (_ for _ in ()).throw(RuntimeError("diagnostic")),
    )
    response = TestClient(app, base_url="http://127.0.0.1:8080").post(
        "/v1/verification/quick", headers={"X-ATOF-Control": "1"}, json={},
    )
    assert response.status_code == 503
    assert "RuntimeError: diagnostic" in response.json()["detail"]


def test_quick_verification_includes_runtime_and_agent_evidence(monkeypatch):
    from atof import quick_verify
    monkeypatch.setattr(quick_verify,"automated",lambda:{"schema":"atof-phase13/1","status":"PASS_LOCAL","total_features":48})
    response=TestClient(app,base_url="http://127.0.0.1:8080").post(
        "/v1/verification/quick",headers={"X-ATOF-Control":"1"},json={})
    assert response.status_code==200
    checks={x["name"]:x for x in response.json()["system_checks"]}
    assert checks["Runtime connectivity"]["status"]=="PASS"
    assert checks["Dashboard and API availability"]["status"]=="PASS"
    assert checks["Feature registry integrity"]["status"]=="PASS"
    assert checks["Actual live model verification"]["status"]=="NOT_TESTED"
