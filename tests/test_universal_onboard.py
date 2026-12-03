import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import pytest
from fastapi.testclient import TestClient
from atof.integrations.universal import create_app
from atof.integrations.universal_onboard import connect, insert, snapshot, export_eclipse
from atof.integrations.universal_security import Registry
from atof.optimizers.universal_bridge import Bridge, load_credential, protect, unprotect

class Engine:
    def enabled(self):return True
    def optimize(self,task,kind,files):
        return {"text":"RuntimeError: database unavailable","request_id":"fixture","before":100,"after":10,
                "features":["coding.error_context"],"reason":"fixture","accepted":True}

@pytest.fixture
def local(tmp_path,monkeypatch):
    monkeypatch.delenv("COPILOT_HOME",raising=False)
    home=tmp_path/"home";home.mkdir()
    root=home/"project";root.mkdir();(root/"app.log").write_text("heartbeat ok\n"*150+"RuntimeError: database unavailable")
    reg=Registry(home/".atof"/"clients.db")
    client=TestClient(create_app(reg,Engine()),base_url="http://127.0.0.1:8080",client=("127.0.0.1",54321))
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):self.send()
        def do_POST(self):self.send()
        def send(self):
            raw=self.rfile.read(int(self.headers.get("Content-Length","0")))
            r=client.request(self.command,self.path,content=raw,headers={k:v for k,v in self.headers.items() if k.lower()!="host"})
            self.send_response(r.status_code);self.send_header("Content-Type","application/json");self.end_headers();self.wfile.write(r.content)
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:yield home,root,reg,server.server_port
    finally:server.shutdown();server.server_close();thread.join(timeout=5);client.close()

def test_both_wizards_and_bridge(local):
    home,root,reg,port=local
    ij=home/"jetbrains";ij.mkdir();cfg=ij/"mcp.json";cfg.write_text('{"servers":{"other":{"command":"existing"}}}')
    for ide,path in (("vscode",home/".copilot"/"mcp-config.json"),("intellij",cfg)):
        result=connect(ide,root,["app.log"],port,path,registry=reg,home=home)
        id=result["client_id"];c=load_credential(reg,id)
        raw=path.read_text()
        assert c["token"] not in raw and "atof.universal_bridge" in raw
        data=json.loads(raw)
        if ide=="intellij":assert data["servers"]["other"]["command"]=="existing"
        bridge=Bridge(reg,id)
        req=lambda method,params=None:{"jsonrpc":"2.0","id":1,"method":method,"params":params or {}}
        assert bridge.forward(req("initialize",{"protocolVersion":"2025-11-25"}))["result"]["protocolVersion"]=="2025-11-25"
        assert bridge.forward({"jsonrpc":"2.0","method":"notifications/initialized"}) is None
        assert len(bridge.forward(req("tools/list"))["result"]["tools"])==2
        answer=bridge.forward(req("tools/call",{"name":"atof_read_context","arguments":{"task":"Analyze error","kind":"error_output","paths":["app.log"]}}))
        assert "database unavailable" in answer["result"]["content"][0]["text"]
        with pytest.raises(ValueError):connect(ide,root,["app.log"],port,path,registry=reg,home=home)
        assert path.read_text()==raw
        reg.revoke(id)
        assert "error" in bridge.forward(req("ping"))
    assert {a["event"] for a in reg.status()["activity"]}>={"initialize","tools_list","candidate_returned"}

def test_reject_project_config_and_wrong_service(local):
    home,root,reg,port=local
    config=root/"mcp.json";config.write_text("{}")
    with pytest.raises(ValueError):connect("intellij",root,["app.log"],port,config,registry=reg,home=home)
    def bad_status(_):raise OSError("unavailable")
    target=home/".copilot"/"mcp-config.json"
    with pytest.raises(OSError):connect("vscode",root,["app.log"],port,target,registry=reg,home=home,status=bad_status)
    assert not target.exists() and not reg.status()["clients"]

def test_credential_roundtrip():
    assert unprotect(protect(b"local fixture"))==b"local fixture"


def test_eclipse_export_then_same_bridge(local):
    home,root,reg,port=local
    response=export_eclipse(root,["app.log"],port,registry=reg)
    assert response["registered"] and not response["configured"]
    id=response["client_id"]
    assert id.startswith("eclipse-")
    credential=load_credential(reg,id)
    server=response["configuration"]["servers"]["atof-universal"]
    assert server["args"]==["-I","-m","atof.universal_bridge","--id",id]
    assert credential["token"] not in json.dumps(response)
    assert reg.status()["clients"]==[{"id":id,"ide":"eclipse"}]
    bridge=Bridge(reg,id)
    def rpc(method,params=None):
        return bridge.forward({"jsonrpc":"2.0","id":1,"method":method,"params":params or {}})
    assert rpc("initialize",{"protocolVersion":"2025-11-25"})["result"]["protocolVersion"]=="2025-11-25"
    assert len(rpc("tools/list")["result"]["tools"])==2
    assert "database unavailable" in rpc("tools/call",{"name":"atof_read_context","arguments":{"task":"Analyze error","kind":"error_output","paths":["app.log"]}})["result"]["content"][0]["text"]
    assert reg.revoke(id)
    assert "error" in rpc("ping")
    assert not (home/"mcp.json").exists()
