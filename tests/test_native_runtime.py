from fastapi.testclient import TestClient
from atof.api import app
from atof.control import set_enabled

def test_native_lifecycle_and_replacement(tmp_path,monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"history.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","1")
    c=TestClient(app,base_url="http://127.0.0.1:8081")
    url="/v1/integrations/copilot-native/event"
    headers={"X-ATOF-Adapter":"1"}
    def call(event,**kwargs):
        r=c.post(url,headers=headers,json={"event":event,"session_ref":"a"*64,"workspace_ref":"b"*64,**kwargs})
        assert r.status_code==200
        return r.json()
    assert call("userPromptSubmitted",task="Explain this application",turn_ref="c"*64)["hook_output"]=={}
    assert call("userPromptTransformed",task="Explain this application")["hook_output"]=={}
    prompt="Analyze the following error log and explain the root cause:\n\n"+"heartbeat ok\n"*150+"RuntimeError: database unavailable"
    transformed=call("userPromptTransformed",task=prompt,transformed_prompt=prompt)
    reduced=transformed["hook_output"]["modifiedTransformedPrompt"]
    assert reduced.startswith("Analyze the following error log and explain the root cause:\n\n")
    assert "RuntimeError: database unavailable" in reduced and len(reduced)<len(prompt)
    assert call("userPromptTransformed",task=prompt,transformed_prompt=prompt+"\nHost attachment")["hook_output"]=={}
    assert call("userPromptTransformed",task="Repeat the following log exactly:\n\n"+prompt,transformed_prompt="Repeat the following log exactly:\n\n"+prompt)["hook_output"]=={}
    body="heartbeat ok\n"*150+"RuntimeError: database unavailable"
    result=call("postToolUse",tool="powershell",command="python run.py",result=body,successful=True)
    text=result["hook_output"]["modifiedResult"]["textResultForLlm"]
    assert "RuntimeError: database unavailable" in text and len(text)<len(body)
    assert not result["provider_savings_verified"]
    logs="".join(f"tests/test_api.py::test_endpoint_{i} PASSED [100%]\n" for i in range(160))+"================= 160 passed in 2.10s =================\n"
    result=call("postToolUse",tool="bash",command="pytest -v",result=logs,successful=True)
    text=result["hook_output"]["modifiedResult"]["textResultForLlm"]
    assert all(f"tests/test_api.py::test_endpoint_{i}\n" in text for i in range(160))
    assert "160 passed in 2.10s" in text
    assert call("postToolUse",tool="read",result=logs,successful=True)["hook_output"]=={}
    assert call("postToolUse",tool="bash",result=body,successful=False)["hook_output"]=={}
    records=c.get("/v1/analytics/history").json()["records"]
    assert all(r["native_session_ref"]=="a"*64 for r in records)
    assert any(r["native_reason"]=="replacement_prepared" for r in records)
    assert next(r for r in records if r["native_event"]=="userPromptSubmitted")["native_turn_ref"]=="c"*64
    assert next(r for r in records if r["native_event"]=="userPromptTransformed")["native_turn_ref"] is None
    assert "heartbeat ok" not in str(records)
    set_enabled(False)
    assert call("userPromptSubmitted",task="ignored")["reason"]=="disabled_or_unavailable"
    assert len(c.get("/v1/analytics/history").json()["records"])==len(records)


def test_phase4_typed_diagnostics_preserve_generated_date_and_reject_attachments(tmp_path,monkeypatch):
    from atof.native_runtime import process,NativeEvent
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"history.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","1")
    prompt="Identify the root cause of the following application error log:\n\n"+"heartbeat ok\n"*150+"RuntimeError: database unavailable"
    wrapper="\n<current_datetime>2026-12-04T12:00:00Z</current_datetime>\n"
    def call(task,transformed):
        return process(NativeEvent(event="userPromptTransformed",session_ref="a"*64,workspace_ref="b"*64,task=task,transformed_prompt=transformed))
    r=call(prompt,wrapper+prompt)
    text=r["hook_output"]["modifiedTransformedPrompt"]
    assert text.startswith(wrapper+"Identify the root cause")
    assert "RuntimeError: database unavailable" in text and len(text)<len(wrapper+prompt)
    assert not r["model_consumption_verified"]
    assert call(prompt,prompt+"\n<attachment>unknown</attachment>")["hook_output"]=={}
    assert call(prompt,prompt+prompt)["hook_output"]=={}
    mixed=prompt.replace("heartbeat ok\n","health check passed\n",1)
    assert call(mixed,mixed)["hook_output"]=={}
    secret=prompt.replace("database unavailable","sk-proj-abcdefghijklmnopqrstuvwxyz12345")
    assert call(secret,secret)["hook_output"]=={}
    set_enabled(False)
    assert call(prompt,wrapper+prompt)["hook_output"]=={}

def test_suggested_short_prompt_requires_exact_host_transformation(tmp_path, monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB", str(tmp_path / "control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB", str(tmp_path / "history.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED", "1")
    c = TestClient(app, base_url="http://127.0.0.1:8081")
    url = "/v1/integrations/copilot-native/event"
    prompt = ("Analyze the following application error log and explain the root cause:\n\n"
              + "heartbeat ok\n" * 20 + "RuntimeError: database unavailable")
    base = {"event": "userPromptTransformed", "session_ref": "a" * 64,
            "workspace_ref": "b" * 64, "task": prompt}
    def call(transformed):
        response = c.post(url, headers={"X-ATOF-Adapter": "1"},
                          json={**base, "transformed_prompt": transformed})
        assert response.status_code == 200
        return response.json()

    answer = call(prompt)
    assert answer["reason"] == "transformed_prompt_replacement_prepared"
    reduced = answer["hook_output"]["modifiedTransformedPrompt"]
    assert "RuntimeError: database unavailable" in reduced and len(reduced) < len(prompt)
    preserved = call(prompt + "\nHost attachment")
    assert preserved["reason"] == "native_prompt_preserved_no_safe_typed_parts"
    assert preserved["hook_output"] == {}



def test_colleague_courtesy_rule_preserves_every_instruction_and_reports_only_execution(tmp_path,monkeypatch):
    from atof.native_runtime import process, NativeEvent
    from atof.native_prompt import compact_user_prompt
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"history.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","1")
    prefix="Could you please "
    task="explain how the application validates customer orders and identifies invalid quantities, and preserve the existing calculation behavior without modifying any files."
    prompt=prefix+task
    wrapper="\n<current_datetime>2026-12-12T10:00:00Z</current_datetime>\n"
    def call(p,t):
        return process(NativeEvent(event="userPromptTransformed",session_ref="a"*64,workspace_ref="b"*64,task=p,transformed_prompt=t))
    assert compact_user_prompt(prompt)==task
    r=call(prompt,wrapper+prompt)
    assert r["hook_output"]=={"modifiedTransformedPrompt":wrapper+task}
    assert not r["model_consumption_verified"] and not r["provider_savings_verified"]
    c=TestClient(app,base_url="http://127.0.0.1:8081")
    row=next(x for x in c.get("/v1/analytics/history").json()["records"] if x["request_id"]==r["request_id"])
    assert [x["id"] for x in row["features"]]==["core.prompt"]
    assert row["before_estimate"]>row["after_estimate"]
    for p in ("Please repeat the following text exactly: "+task, prefix+task+" maybe",prefix+task+"\n"+task):
        assert call(p,p)["hook_output"]=={}
    assert call(prompt,prompt+"\nHost attachment")["hook_output"]=={}
    set_enabled(False)
    assert call(prompt,prompt)["hook_output"]=={}
