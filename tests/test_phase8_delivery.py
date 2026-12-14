"""Local transport proof, not live model acceptance."""
import io
import json
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from fastapi.testclient import TestClient
import pytest
from atof.analytics import history
from atof.universal import create_app
from atof.universal_security import Registry
from atof.universal_bridge import Bridge,save_credential,serve
from atof.delivery_receipts import issue,acknowledge
from atof.native_runtime import process,NativeEvent

RAW="heartbeat ok\n"*150+"RuntimeError: database unavailable"

@pytest.fixture
def local(tmp_path,monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"analytics.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","1")
    root=tmp_path/"project";root.mkdir();(root/"app.log").write_text(RAW)
    reg=Registry(tmp_path/"clients.db")
    vs=reg.approve("vs","vscode",root,["app.log"])
    ij=reg.approve("ij","intellij",root,["app.log"])
    client=TestClient(create_app(reg),base_url="http://127.0.0.1:8080",client=("127.0.0.1",12345))
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            raw=self.rfile.read(int(self.headers.get("Content-Length","0")))
            res=client.post(self.path,content=raw,headers={k:v for k,v in self.headers.items() if k.lower()!="host"})
            self.send_response(res.status_code)
            for k,v in res.headers.items():
                if k.lower() in ("content-type","x-atof-handoff-request","x-atof-handoff-challenge"):self.send_header(k,v)
            self.end_headers();self.wfile.write(res.content)
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    for cid,key in (("vs",vs),("ij",ij)):save_credential(reg,cid,server.server_port,key)
    try:yield reg,client,vs,ij
    finally:server.shutdown();server.server_close();thread.join(timeout=5);client.close()

def rpc():
    return {"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"atof_read_context","arguments":{"task":"Analyze error diagnostics","kind":"error_output","paths":["app.log"]}}}

def test_bridge_receipt_after_flush_only_and_no_model_tracking_token(local):
    reg,client,vs,ij=local
    bridge=Bridge(reg,"ij")
    reply=bridge.forward(rpc())
    assert "database unavailable" in reply["result"]["content"][0]["text"]
    first=history()["records"][0]
    assert first["delivery_stage"]=="server_candidate_prepared"
    assert "challenge" not in json.dumps(reply)
    assert first["handoff_emitted_at"] is None
    output=io.BytesIO()
    serve(bridge,io.BytesIO(json.dumps(rpc()).encode()+b"\n"),output)
    value=json.loads(output.getvalue())
    assert "challenge" not in json.dumps(value)
    latest=history()["records"][0]
    assert latest["delivery_stage"]=="adapter_output_emitted"
    assert latest["handoff_emitted_at"]
    assert not latest["model_consumption_verified"] and not latest["provider_savings_verified"]
    assert reg.client_activity("ij")["latest_candidate"]["delivery_stage"]=="adapter_output_emitted"
    assert reg.client_activity("vs")["latest_candidate"] is None
    assert history()["records"][1]["delivery_stage"]=="server_candidate_prepared"

def test_cross_grant_receipt_rejected_and_idempotent(local):
    reg,client,vs,ij=local
    bridge=Bridge(reg,"vs");bridge.forward(rpc())
    _,receipt=bridge.pending_handoff
    url="/v1/universal/handoff"
    def post(key,data=receipt):return client.post(url,json=data,headers={"Authorization":"Bearer "+key})
    assert post(ij).status_code==404
    assert post(vs,{**receipt,"challenge":"z"*43}).status_code==404
    assert client.post(url,json=receipt).status_code==401
    assert post(vs).status_code==200
    first=history()["records"][0]["handoff_emitted_at"]
    assert post(vs).status_code==200
    assert history()["records"][0]["handoff_emitted_at"]==first
    assert receipt["challenge"] not in json.dumps(history())
    assert receipt["challenge"].encode() not in reg.path.read_bytes()

def test_failed_stdout_does_not_acknowledge(local):
    reg,client,vs,ij=local
    class Broken(io.BytesIO):
        def flush(self):raise OSError("broken pipe")
    with pytest.raises(OSError):
        serve(Bridge(reg,"vs"),io.BytesIO(json.dumps(rpc()).encode()+b"\n"),Broken())
    assert history()["records"][0]["delivery_stage"]=="server_candidate_prepared"

def test_native_receipt_scope_expiry_and_disabled_analytics(local,monkeypatch):
    reply=process(NativeEvent(event="postToolUse",session_ref="a"*64,workspace_ref="b"*64,
        tool="powershell",result=RAW,successful=True))
    receipt=reply["handoff_receipt"]
    assert history()["records"][0]["delivery_stage"]=="server_candidate_prepared"
    assert not acknowledge(receipt,"mcp_bridge","vs")
    assert issue(receipt["request_id"],"native_hook") is None
    import atof.delivery_receipts as receipts
    now=receipts.time.time()
    monkeypatch.setattr(receipts.time,"time",lambda:now+301)
    assert not acknowledge(receipt,"native_hook")
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","0")
    reply=process(NativeEvent(event="postToolUse",session_ref="a"*64,workspace_ref="b"*64,
        tool="powershell",result=RAW,successful=True))
    assert reply["hook_output"] and "handoff_receipt" not in reply


@pytest.mark.parametrize("surface,agent",[("codex_cli","codex"),("codex_ide","codex"),("claude_code_cli","claude"),("claude_code_ide","claude")])
def test_multiagent_receipts_are_grant_scoped_and_acknowledged_after_flush(local,surface,agent):
    reg,client,vs,ij=local
    from atof.universal_bridge import load_credential
    from atof.control import set_enabled
    root=reg.authenticate("Bearer "+vs).root
    cid=surface+"-test"
    token=reg.approve(cid,surface,root,["app.log"])
    save_credential(reg,cid,load_credential(reg,"vs")["port"],token)
    bridge=Bridge(reg,cid)
    reply=bridge.forward(rpc())
    record=history()["records"][0]
    assert record["agent"]==agent and record["client_surface"]==surface
    assert record["delivery_stage"]=="server_candidate_prepared"
    assert "database unavailable" in reply["result"]["content"][0]["text"]
    assert record["reduction_estimate"]>0
    assert [f["id"] for f in record["features"]]==["coding.error_context"]
    _,receipt=bridge.pending_handoff
    assert receipt["request_id"]==record["request_id"]
    assert client.post("/v1/universal/handoff",json=receipt,headers={"Authorization":"Bearer "+vs}).status_code==404
    output=io.BytesIO()
    serve(bridge,io.BytesIO(json.dumps(rpc()).encode()+b"\n"),output)
    latest=history()["records"][0]
    assert latest["delivery_stage"]=="adapter_output_emitted"
    assert latest["agent"]==agent
    assert not latest["model_consumption_verified"] and not latest["provider_savings_verified"]
    assert reg.client_activity(cid)["latest_candidate"]["delivery_stage"]=="adapter_output_emitted"
    assert "challenge" not in output.getvalue().decode()
    set_enabled(False)
    off=bridge.forward(rpc())
    assert "OFF" in off["result"]["content"][0]["text"]
    assert bridge.pending_handoff is None
