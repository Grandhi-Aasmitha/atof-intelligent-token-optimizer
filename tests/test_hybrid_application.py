import json
import pytest
from fastapi.testclient import TestClient
from atof.api.api import app
from atof.optimizers.application import ApplicationRequest, ApplicationRuntime, prepare
from atof.optimizers.review_runtime import Receipt
from atof.authentication.control import set_enabled
from atof.telemetry.analytics import history
from atof.optimizers.delivery import choose

@pytest.fixture(autouse=True)
def isolate(tmp_path,monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"analytics.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","1")

def request(**kw):
    return ApplicationRequest(task="Explain database timeout",authorized=True,
        retrieval=[{"id":"required","text":"Database timeout"},
                   {"id":"other","text":"Unrelated office supplies "*150,"score":.01,"optional":True}],
        top_k=1,**kw)

def test_shared_delivery_gate_rejects_unverified_or_not_smaller():
    orig="same long text "*100
    assert choose(orig,"short",eligible=True,fidelity="passed",features=["f"],enabled=True).accepted
    for args in (dict(enabled=False),dict(fidelity="rejected"),dict(eligible=False),dict(features=[])):
        options=dict(eligible=True,fidelity="passed",features=["f"],enabled=True);options.update(args)
        assert choose(orig,"short",**options).payload==orig
    assert not choose(orig,orig,eligible=True,fidelity="passed",features=["f"],enabled=True).accepted

def test_rag_actual_sdk_dispatch_and_off():
    sent=[]
    def sender(body):
        sent.append(body)
        return Receipt("Database timeout",100,10,None,"fixture")
    rt=ApplicationRuntime(sender,"fixture","approved-test",supports_prompt_cache=True,supports_output_cap=True)
    req=request(prefix="Immutable instructions",required_terms=["database","timeout"],prompt_cache=True,output_cap=96)
    with pytest.raises(PermissionError):rt.dispatch(req)
    on=rt.dispatch(req,authorized=True)
    assert on["report"]["executed_features"]==["core.rag_retrieval"]
    assert on["runtime"]["runtime_features"]==["core.output_token"]
    assert "Unrelated office" not in sent[0]["input"]
    assert sent[0]["input"].startswith("Immutable instructions")
    assert sent[0]["max_output_tokens"]==96 and "prompt_cache_key" in sent[0]
    set_enabled(False)
    off=rt.dispatch(req,authorized=True)
    assert not off["report"]["executed_features"]
    assert "Unrelated office" in sent[1]["input"] and sent[1]["max_output_tokens"]==256
    assert "prompt_cache_key" not in sent[1]
    assert len(sent)==2
    assert history()["records"][0]["application_effects"]["model_calls"]==1
    assert "Unrelated office" not in json.dumps(history())

def test_cache_hit_and_distinct_original_context():
    sent=[]
    def sender(body):
        sent.append(body);return Receipt("Database timeout",100,10,None,"fixture")
    rt=ApplicationRuntime(sender,"fixture","scope")
    r=request(cacheable=True,revision="v1",required_terms=["database"])
    assert rt.dispatch(r,authorized=True)["runtime"]["model_calls"]==1
    hit=rt.dispatch(r,authorized=True)
    assert hit["runtime"]["model_calls"]==0 and hit["runtime"]["runtime_features"]==["core.response_cache"]
    assert not hit["report"]["executed_features"]
    changed=r.model_copy(update={"retrieval":[r.retrieval[0],r.retrieval[1].model_copy(update={"text":"Different optional material "*150})]})
    assert rt.dispatch(changed,authorized=True)["runtime"]["model_calls"]==1
    assert len(sent)==2

def test_fact_preparation_rest_and_status():
    c=TestClient(app,base_url="http://127.0.0.1:8081")
    req=ApplicationRequest(task="Review facts",authorized=True,facts=[{"subject":f"app{i}","predicate":"failure","object":"timeout"} for i in range(40)])
    route="/v1/applications/prepare"
    assert c.post(route,json=req.model_dump()).status_code==403
    r=c.post(route,headers={"X-ATOF-Adapter":"1"},json=req.model_dump()).json()
    assert r["report"]["executed_features"]==["core.semantic_compression"] and r["estimated_reduction_tokens"]>0
    assert not r["model_consumption_verified"]
    assert [p["id"] for p in c.get("/v1/hybrid/status").json()["paths"]]==["application","codex","workspace"]
