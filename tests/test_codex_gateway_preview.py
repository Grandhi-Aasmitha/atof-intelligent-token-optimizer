import json
import httpx
from fastapi.testclient import TestClient
from atof.integrations.codex_gateway import create_app
from atof.authentication.control import set_enabled
from atof.telemetry.analytics import recorded_usage

def test_gateway_provenance_off_and_usage(tmp_path,monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"history.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","1")
    gateway="g"*40;upstream="approved-key";requests=[]
    def provider(req):
        assert req.url.host=="api.openai.com" and req.headers["authorization"]=="Bearer "+upstream
        raw=req.content;requests.append(raw)
        value=json.loads(raw)
        return httpx.Response(200,json={"id":"r"+str(len(requests)),"status":"completed","model":"fixture",
            "output":[{"type":"function_call","name":"exec_command","call_id":"call"+str(len(requests))}],
            "usage":{"input_tokens":100,"output_tokens":10,"input_tokens_details":{"cached_tokens":20}}})
    app=create_app(gateway_token=gateway,upstream_key=upstream,approved_models={"fixture"},transport=httpx.MockTransport(provider))
    client=TestClient(app,base_url="http://127.0.0.1:8769")
    h={"Authorization":"Bearer "+gateway}
    url="/v1/responses"
    assert client.post(url,json={"model":"fixture","input":"test"}).status_code==403
    first=b'{"model":"fixture","input":"test"}'
    assert client.post(url,content=first,headers=h).status_code==200 and requests[-1]==first
    raw="heartbeat ok\n"*150+"RuntimeError: database unavailable"
    data={"model":"fixture","previous_response_id":"r1","input":[{"type":"function_call_output","call_id":"call1","output":raw}]}
    assert client.post(url,json=data,headers=h).status_code==200
    output=json.loads(requests[-1])["input"][0]["output"]
    assert len(output)<len(raw) and "RuntimeError: database unavailable" in output
    assert client.post(url,json=data,headers=h).status_code==200 and json.loads(requests[-1])==data
    set_enabled(False)
    data["previous_response_id"]="r3";data["input"][0]["call_id"]="call3"
    assert client.post(url,json=data,headers=h).status_code==200 and json.loads(requests[-1])==data
    assert len(recorded_usage())==4
    assert all(not r["verified_provider_savings"] for r in recorded_usage())
