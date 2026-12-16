"""Run the packaged hook process against the real API via a local bridge.
Simulates documented host stdin; not proof of live host acceptance."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
import os
import subprocess
import sys
from fastapi.testclient import TestClient
from atof.api import app
from atof.control import set_enabled

def test_native_hook_actual_process(tmp_path,monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"history.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","1")
    client=TestClient(app,base_url="http://127.0.0.1:8081")
    class Bridge(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):self.forward()
        def do_POST(self):self.forward()
        def forward(self):
            raw=self.rfile.read(int(self.headers.get("Content-Length","0")))
            reply=client.request(self.command,self.path,content=raw,
                    headers={"X-ATOF-Adapter":self.headers.get("X-ATOF-Adapter",""),"Content-Type":"application/json"})
            self.send_response(reply.status_code)
            self.send_header("Content-Type","application/json")
            self.end_headers()
            self.wfile.write(reply.content)
    server=ThreadingHTTPServer(("127.0.0.1",0),Bridge)
    worker=Thread(target=server.serve_forever,daemon=True);worker.start()
    env={**os.environ,"ATOF_NATIVE_WORKSPACE":str(tmp_path),"ATOF_NATIVE_ORIGIN":f"http://127.0.0.1:{server.server_port}"}
    script=Path(__file__).resolve().parents[1]/"ide"/"vscode"/"native-hook.py"
    from atof import native_hook
    assert Path(native_hook.__file__).read_bytes()==script.read_bytes()
    def run(event,payload):
        result=subprocess.run([sys.executable,"-I",str(script),event],
            input=json.dumps({"sessionId":"fixture-session","cwd":str(tmp_path),**payload}),
            capture_output=True,text=True,env=env,timeout=20,check=True)
        return json.loads(result.stdout)
    try:
        prompt="Analyze the following error log and explain the root cause:\n\n"+"heartbeat ok\n"*150+"RuntimeError: database unavailable"
        assert run("userPromptSubmitted",{"prompt":prompt})=={}
        answer=run("userPromptTransformed",{"prompt":prompt,"transformedPrompt":prompt})
        assert "RuntimeError: database unavailable" in answer["modifiedTransformedPrompt"]
        assert len(answer["modifiedTransformedPrompt"])<len(prompt)
        result="heartbeat ok\n"*150+"RuntimeError: database unavailable"
        answer=run("postToolUse",{"toolName":"powershell","toolArgs":{"command":"Get-Content -Raw app.log"},
                   "toolResult":{"resultType":"success","textResultForLlm":result}})
        assert len(answer["modifiedResult"]["textResultForLlm"])<len(result)
        history=client.get("/v1/analytics/history").json()["records"]
        assert {r["native_reason"] for r in history}=={"prompt_observed","transformed_prompt_replacement_prepared","replacement_prepared"}
        assert "heartbeat ok" not in json.dumps(history)
        assert all(r["delivery_stage"]=="adapter_output_emitted" and r["handoff_emitted_at"] for r in history if r["native_reason"] in ("replacement_prepared","transformed_prompt_replacement_prepared"))
        assert all(not r["model_consumption_verified"] and not r["provider_savings_verified"] for r in history)
        assert "challenge" not in json.dumps(history)
        set_enabled(False)
        assert run("userPromptTransformed",{"prompt":prompt,"transformedPrompt":prompt})=={}
        assert len(client.get("/v1/analytics/history").json()["records"])==3
    finally:
        server.shutdown();server.server_close();worker.join(timeout=5);client.close()
