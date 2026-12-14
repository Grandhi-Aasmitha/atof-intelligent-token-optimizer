import json
import pytest
from atof.agent_dispatch import parse_host, compare, quality

def test_host_counts_and_quality():
    answer='{"exception":"RuntimeError","retry_limit":3}'
    events=[{"type":"item.completed","item":{"type":"agent_message","text":answer}},
            {"type":"turn.completed","usage":{"input_tokens":900,"cached_input_tokens":300,"output_tokens":30}}]
    codex=parse_host("codex","\n".join(json.dumps(x) for x in events))
    assert codex["input_tokens"]==900 and codex["quality_passed"] and codex["actual_model"] is None
    result={"type":"result","subtype":"success","is_error":False,"result":answer,
            "usage":{"input_tokens":100,"cache_read_input_tokens":300,"cache_creation_input_tokens":20,"output_tokens":20},
            "modelUsage":{"claude-test":{}}}
    claude=parse_host("claude",json.dumps(result))
    assert claude["input_tokens"]==420 and claude["actual_model"]=="claude-test"
    del result["usage"]["cache_creation_input_tokens"]
    assert parse_host("claude",json.dumps(result))["input_tokens"] is None
    assert not quality('{"exception":"RuntimeError","retry_limit":true}')
    with pytest.raises(ValueError):parse_host("codex",'{"type":"turn.failed"}')

@pytest.mark.parametrize("agent",["codex","claude"])
def test_synthetic_dispatch(monkeypatch,tmp_path,agent):
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    from atof.control import set_enabled,set_agent_enabled
    set_enabled(True)
    set_agent_enabled(agent,True)
    calls=[]
    def send(prompt):
        calls.append(prompt)
        return {"input_tokens":1000 if len(calls)==1 else 400,"output_tokens":30,"quality_passed":True,"actual_model":"test-model"}
    with pytest.raises(PermissionError):compare(agent,"test-model",send)
    assert not calls
    r=compare(agent,"test-model",send,authorized=True)
    assert len(calls)==2
    assert r["synthetic_quality_and_delivery_passed"]
    assert len(calls[1])<len(calls[0])
    assert r["observed_host_input_token_difference"]==600
    assert r["provider_savings_verified"] is False
    set_agent_enabled(agent,False)
    with pytest.raises(ValueError):compare(agent,"test-model",send,authorized=True)
    assert len(calls)==2


def test_real_selected_codex_dispatch_policy_and_consent(tmp_path,monkeypatch):
    from atof.agent_dispatch import ask_codex,EVIDENCE
    from atof.control import set_enabled,set_agent_enabled
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.delenv("ATOF_ENTERPRISE_POLICY_FILE",raising=False)
    task="Identify the exception and retry limit without changing files."
    value={"task":task,"evidence":EVIDENCE}
    seen=[]
    def send(prompt):
        seen.append(json.loads(prompt))
        return {"answer":"RuntimeError; retry limit 3","input_tokens":123,"output_tokens":10}
    with pytest.raises(PermissionError):ask_codex(value,"fixture",send)
    assert not seen
    set_enabled(True);set_agent_enabled("codex",True)
    on=ask_codex(value,"fixture",send,authorized=True)
    assert on["report"]["optimized_payload_submitted"]
    assert on["report"]["executed_features"]==["coding.error_context"]
    assert seen[-1]["task"]==task and len(seen[-1]["evidence"])<len(EVIDENCE)
    assert "retry limit=3" in seen[-1]["evidence"]
    assert on["report"]["host_usage"]["input_tokens"]==123
    assert on["report"]["provider_savings_verified"] is False
    set_agent_enabled("codex",False)
    off=ask_codex(value,"fixture",send,authorized=True)
    assert seen[-1]==value and not off["report"]["executed_features"]
    with pytest.raises(ValueError):ask_codex({"task":task,"evidence":"Authorization: Bearer sensitivefixture"},"fixture",send,authorized=True)
    assert len(seen)==2

def test_selected_codex_failed_sender_not_retried(tmp_path,monkeypatch):
    from atof.agent_dispatch import ask_codex,EVIDENCE
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    calls=[]
    def send(prompt):
        calls.append(prompt)
        raise TimeoutError()
    result=ask_codex({"task":"Diagnose error","evidence":EVIDENCE},"fixture",send,authorized=True)
    assert len(calls)==1 and result["status"]=="submission_unconfirmed"
    assert result["report"]["executed_features"]==[]
