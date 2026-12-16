import hashlib
import json
import secrets
import time
import pytest
from fastapi.testclient import TestClient
from atof.cloud_api import create_app
from atof.cloud_security import credentials, Receipts
from atof.control import set_enabled

def grant(name, token, scopes, expiry=None):
    return {"id":name,"sha256":hashlib.sha256(token.encode()).hexdigest(),
            "scopes":scopes,"expires_at":int(time.time())+300 if expiry is None else expiry}

def header(token):
    return {"Authorization":"Bearer "+token}

def test_scoped_cloud_contract(tmp_path,monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.delenv("ATOF_ENTERPRISE_POLICY_FILE",raising=False)
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","1")
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"analytics.db"))
    set_enabled(True)
    a,b,c,d=[secrets.token_urlsafe(32) for _ in range(4)]
    cfg=json.dumps([grant("a",a,["read","optimize","compare","receipt"]),
                    grant("b",b,["read","receipt"]),grant("c",c,["optimize"]),
                    grant("expired",d,["read"],1)])
    with TestClient(create_app(client_config=cfg)) as client:
        assert client.get("/health").status_code==200
        assert client.get("/ready").status_code==200
        assert client.get("/v1/features",headers=header(d)).status_code==401
        assert client.get("/v1/cloud/capabilities",headers=header(a)).json()["api_version"]=="atof-cloud/1"
        assert client.get("/v1/policy",headers=header(a)).json()["enabled"]
        data={"task":"Analyze error","context":"heartbeat ok\n"*150+"RuntimeError: database unavailable",
              "context_type":"error_output","ide":"api","authorized":True}
        assert client.post("/v1/optimize",headers=header(b),json=data).status_code==403
        assert client.post("/v1/optimize",headers=header(c),json={**data,"record_metadata":True}).status_code==403
        plan=client.post("/v1/detect",headers=header(a),json=data).json()
        assert "coding.error_context" in plan["selected_features"] and not plan["executed"]
        paired=client.post("/v1/compare",headers=header(a),json=data).json()
        assert paired["estimated_tokens_saved"]>0 and paired["model_calls"]==0
        assert paired["actual_provider_tokens_saved"] is None
        assert not paired["provider_savings_verified"]
        assert client.get("/v1/analytics/summary",headers=header(a)).json()["retained_candidates"]==0
        result=client.post("/v1/cloud/optimize",headers=header(a),json={**data,"record_metadata":True}).json()
        assert result["receipt_available"] and result["measurement_level"]==1
        assert result["executed_features"]==["coding.error_context"]
        receipt={"request_id":result["request_id"],"outcome":"adapter_output_emitted"}
        assert client.post("/v1/delivery/ack",headers=header(b),json=receipt).status_code==404
        for _ in range(2):
            ack=client.post("/v1/delivery/ack",headers=header(a),json=receipt).json()
            assert ack["recorded"] and not ack["model_consumption_verified"]
        summary=client.get("/v1/analytics/summary",headers=header(a)).json()
        assert summary["adapter_reported_emissions"]==1
        assert client.get("/v1/analytics/summary",headers=header(b)).json()["retained_candidates"]==0
        assert "heartbeat" not in str(summary)
        set_enabled(False)
        assert client.post("/v1/compare",headers=header(a),json=data).json()["estimated_tokens_saved"]==0
        assert client.post("/v1/optimize",headers=header(a),json={**data,"context":"client_secret=synthetic"}).status_code==422
        assert client.post("/v1/optimize",headers={**header(a),"Content-Type":"application/json"},
                           content='{"task":"x","task":"y"}').status_code==422
        assert client.get("/mcp",headers=header(a)).status_code==404
        assert not (tmp_path/"analytics.db").exists()

def test_config_limits_and_receipt_expiry():
    token=secrets.token_urlsafe(32)
    cfg=json.dumps([grant("test",token,["read","receipt"])])
    with pytest.raises(ValueError):credentials(token,cfg)
    with pytest.raises(ValueError):credentials(config=json.dumps([grant("a",token,["invalid"])]))
    with pytest.raises(ValueError):credentials(config=json.dumps([grant("a",token,["read"]),grant("b",token,["read"])]))
    with TestClient(create_app(client_config=cfg,per_minute=1)) as c:
        assert c.get("/v1/features",headers=header(token)).status_code==200
        assert c.get("/v1/features",headers=header(token)).status_code==429
        assert c.get("/health").status_code==200
    now=[0]
    store=Receipts(limit=1,ttl=10,clock=lambda:now[0])
    principal=credentials(config=cfg)[0]
    from uuid import uuid4
    rid=str(uuid4())
    store.add(principal,{"request_id":rid,"original_estimated_tokens":10,
                         "optimized_estimated_tokens":3,"executed_features":["coding.error_context"]})
    assert store.acknowledge(principal,rid)
    now[0]=11
    assert not store.acknowledge(principal,rid)
    assert store.summary(principal)["retained_candidates"]==0
