import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import pytest
from fastapi.testclient import TestClient
from atof.universal import create_app
from atof.universal_onboard import connect, insert, snapshot, export_eclipse, entry
from atof.universal_security import Registry
from atof.universal_bridge import Bridge, load_credential, protect, unprotect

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

def test_packaged_runtime_mcp_entry_uses_frozen_subcommand(monkeypatch,tmp_path):
    import sys
    monkeypatch.setattr(sys,"frozen",True,raising=False)
    monkeypatch.setattr(sys,"executable",str(tmp_path/"ATOF-Runtime.exe"))
    value=entry("vscode",sys.executable,"vscode-"+"a"*16)
    assert value["command"]==sys.executable
    assert value["args"]==["mcp","--id","vscode-"+"a"*16]

def test_safe_disconnect_preserves_other_mcp_entries(local,monkeypatch):
    import sys
    from atof.universal_onboard import disconnect
    from atof.universal_bridge import location
    home,root,reg,port=local
    target=home/".copilot"/"mcp-config.json"
    target.parent.mkdir()
    target.write_text(json.dumps({"mcpServers":{"existing":{"command":"other.exe"}}}))
    result=connect("vscode",root,["app.log"],port,target,registry=reg,home=home)
    client_id=result["client_id"]
    credential=location(reg,client_id)
    assert credential.is_file()
    reg.revoke(client_id)  # Expired/revoked grants can still be removed safely.
    monkeypatch.setattr(sys,"frozen",True,raising=False)
    monkeypatch.setattr(sys,"executable",str(home/"ATOF-Runtime.exe"))
    removed=disconnect("vscode",root,target,registry=reg,home=home)
    assert removed=={"removed":True,"state":"disconnected"}
    data=json.loads(target.read_text())
    assert data["mcpServers"]=={"existing":{"command":"other.exe"}}
    assert not credential.exists()
    assert not reg.status()["clients"]

def test_intellij_disconnect_preserves_existing_mcp_servers(local,monkeypatch):
    import sys
    from atof.universal_onboard import disconnect
    from atof.universal_bridge import location
    home,root,reg,port=local
    target=home/".config"/"github-copilot"/"intellij"/"mcp.json"
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps({"servers":{"existing":{"type":"http","url":"http://127.0.0.1:9988/mcp"}}}))
    monkeypatch.setattr(sys,"frozen",True,raising=False)
    monkeypatch.setattr(sys,"executable",str(home/"ATOF-Runtime.exe"))
    result=connect("intellij",root,["app.log"],port,target,registry=reg,home=home)
    client_id=result["client_id"];credential=location(reg,client_id)
    reg.revoke(client_id)
    removed=disconnect("intellij",root,target,registry=reg,home=home)
    assert removed=={"removed":True,"state":"disconnected"}
    data=json.loads(target.read_text())
    assert data["servers"]=={"existing":{"type":"http","url":"http://127.0.0.1:9988/mcp"}}
    assert not credential.exists() and not reg.status()["clients"]

def test_intellij_disconnect_cli_is_supported(monkeypatch,capsys,tmp_path):
    import atof.universal_onboard as onboard
    monkeypatch.setattr(onboard,"disconnect",lambda ide,workspace,config:{"removed":True,"state":"disconnected"})
    assert onboard.main(["--ide","intellij","--workspace",str(tmp_path),"--config",str(tmp_path/"mcp.json"),"--remove"])==0
    assert json.loads(capsys.readouterr().out)=={"removed":True,"state":"disconnected"}

def test_disconnect_refuses_modified_atof_entry(local):
    from atof.universal_onboard import disconnect
    home,root,reg,port=local
    target=home/".copilot"/"mcp-config.json"
    result=connect("vscode",root,["app.log"],port,target,registry=reg,home=home)
    data=json.loads(target.read_text())
    data["mcpServers"]["atof-universal"]["command"]="unrelated.exe"
    target.write_text(json.dumps(data))
    original=target.read_bytes()
    with pytest.raises(ValueError,match="not recognized|changed"):
        disconnect("vscode",root,target,registry=reg,home=home)
    assert target.read_bytes()==original
    assert reg.status()["clients"][0]["id"]==result["client_id"]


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
    assert reg.status()["clients"]==[{"id":id,"ide":"eclipse","surface":"eclipse","agent":"copilot"}]
    bridge=Bridge(reg,id)
    def rpc(method,params=None):
        return bridge.forward({"jsonrpc":"2.0","id":1,"method":method,"params":params or {}})
    assert rpc("initialize",{"protocolVersion":"2025-11-25"})["result"]["protocolVersion"]=="2025-11-25"
    assert len(rpc("tools/list")["result"]["tools"])==2
    assert "database unavailable" in rpc("tools/call",{"name":"atof_read_context","arguments":{"task":"Analyze error","kind":"error_output","paths":["app.log"]}})["result"]["content"][0]["text"]
    assert reg.revoke(id)
    assert "error" in rpc("ping")
    assert not (home/"mcp.json").exists()


def test_phase3_discovery_and_exact_recovery(local,monkeypatch):
    from atof.universal_onboard import discover,inspect_registration
    home,root,reg,port=local
    monkeypatch.delenv("LOCALAPPDATA",raising=False);monkeypatch.delenv("XDG_CONFIG_HOME",raising=False)
    target=home/".copilot"/"mcp-config.json"
    assert discover("vscode",root,home)["config"]==str(target)
    assert inspect_registration("vscode",root,port,target,registry=reg,home=home)["state"]=="not_configured"
    assert not target.parent.exists()
    result=connect("vscode",root,["app.log"],port,target,registry=reg,home=home)
    original=target.read_bytes()
    recovered=inspect_registration("vscode",root,port,target,registry=reg,home=home)
    assert recovered["state"]=="registered" and recovered["client_id"]==result["client_id"]
    assert recovered["file_count"]==1 and target.read_bytes()==original
    assert len(reg.status()["clients"])==1
    other=home/"other";other.mkdir()
    assert inspect_registration("vscode",other,port,target,registry=reg,home=home)["state"]=="conflict"
    reg.revoke(result["client_id"])
    assert inspect_registration("vscode",root,port,target,registry=reg,home=home)["state"]=="conflict"
    assert target.read_bytes()==original

def test_phase3_intellij_unique_existing_config(local,monkeypatch):
    from atof.universal_onboard import discover,inspect_registration
    home,root,reg,port=local
    monkeypatch.delenv("LOCALAPPDATA",raising=False);monkeypatch.delenv("XDG_CONFIG_HOME",raising=False)
    assert discover("intellij",root,home)["state"]=="missing"
    p=home/".config/github-copilot/intellij/mcp.json"
    p.parent.mkdir(parents=True);p.write_text('{"servers":{"existing":{"command":"other"}}}')
    assert discover("intellij",root,home)=={"state":"found","config":str(p)}
    result=connect("intellij",root,["app.log"],port,p,registry=reg,home=home)
    assert inspect_registration("intellij",root,port,p,registry=reg,home=home)["client_id"]==result["client_id"]
    other=home/"AppData/Local/github-copilot/intellij/mcp.json"
    other.parent.mkdir(parents=True);other.write_text('{"servers":{}}')
    assert discover("intellij",root,home)=={"state":"ambiguous","config":None}
    assert "existing" in json.loads(p.read_text())["servers"]

def test_phase3_modified_entry_not_reused(local):
    from atof.universal_onboard import inspect_registration
    home,root,reg,port=local
    p=home/".copilot/mcp-config.json"
    connect("vscode",root,["app.log"],port,p,registry=reg,home=home)
    data=json.loads(p.read_text());data["mcpServers"]["atof-universal"]["command"]="unknown.exe";p.write_text(json.dumps(data))
    assert inspect_registration("vscode",root,port,p,registry=reg,home=home)["state"]=="conflict"


def test_phase5_guidance_opt_in_restore_and_conflict(local):
    from atof.intellij_guidance import configure, BLOCK
    home,root,reg,port=local
    cfg=home/"jetbrains"/"mcp.json";cfg.parent.mkdir();cfg.write_text('{"servers":{"existing":{"command":"other"}}}')
    opts=dict(port=port,config=cfg,registry=reg,home=home)
    assert configure(root,"inspect",**opts)=={"state":"missing"}
    assert not (root/".github").exists()
    with pytest.raises(ValueError):configure(root,"enable",**opts)
    with pytest.raises(ValueError):configure(root,"enable",confirm=True,**opts)
    assert not (root/".github").exists()
    result=connect("intellij",root,["app.log"],port,cfg,registry=reg,home=home)
    folder=root/".github";folder.mkdir()
    target=folder/"copilot-instructions.md";original=b"\xef\xbb\xbf# Existing rules\r\nKeep project conventions.\r\n"
    target.write_bytes(original)
    assert configure(root,"enable",confirm=True,**opts)["client_id"]==result["client_id"]
    assert target.read_bytes()==original+BLOCK
    assert configure(root,"enable",confirm=True,**opts)["state"]=="configured"
    assert target.read_bytes()==original+BLOCK
    target.write_bytes(original+BLOCK+b"User changed this\n")
    assert configure(root,"inspect",**opts)["state"]=="conflict"
    with pytest.raises(ValueError):configure(root,"disable",confirm=True,**opts)
    target.write_bytes(original+BLOCK)
    reg.revoke(result["client_id"])
    assert configure(root,"disable",confirm=True,**opts)["state"]=="missing"
    assert target.read_bytes()==original
    with pytest.raises(ValueError):configure(root,"enable",confirm=True,**opts)

def test_phase5_client_activity_is_scoped_and_keeps_last_candidate(local):
    from urllib.request import urlopen
    home,root,reg,port=local
    cfg=home/"jetbrains"/"mcp.json";cfg.parent.mkdir();cfg.write_text('{"servers":{}}')
    ij=connect("intellij",root,["app.log"],port,cfg,registry=reg,home=home)["client_id"]
    vs=connect("vscode",root,["app.log"],port,home/".copilot"/"mcp-config.json",registry=reg,home=home)["client_id"]
    def status(id):
        with urlopen(f"http://127.0.0.1:{port}/v1/universal/clients/{id}/activity",timeout=5) as r:return json.load(r)
    assert status(ij)["latest_event"] is None
    bridge=Bridge(reg,ij)
    def rpc(method,params=None):return bridge.forward({"jsonrpc":"2.0","id":1,"method":method,"params":params or {}})
    rpc("initialize",{"protocolVersion":"2025-11-25"});rpc("tools/list")
    rpc("tools/call",{"name":"atof_read_context","arguments":{"task":"Analyze error","kind":"error_output","paths":["app.log"]}})
    rpc("tools/call",{"name":"atof_read_context","arguments":{"task":"Analyze error","kind":"error_output","paths":["unknown.log"]}})
    info=status(ij)
    assert info["initialize_observed"] and info["tools_list_observed"]
    assert info["latest_outcome"]["event"]=="skipped"
    assert info["latest_candidate"]["saved_estimate"]==90
    assert info["retained_skips"]==1
    assert not info["provider_savings_verified"] and not info["model_consumption_verified"]
    assert status(vs)["latest_candidate"] is None
    assert "heartbeat ok" not in json.dumps(info)
    reg.revoke(ij)
    from urllib.error import HTTPError
    with pytest.raises(HTTPError) as exc:status(ij)
    assert exc.value.code==404
