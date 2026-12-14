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
