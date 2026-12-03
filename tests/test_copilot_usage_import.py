import json
import pytest
from atof.telemetry.copilot_usage import import_usage

def test_import_explicit_journal_dedup(tmp_path):
    event={"type":"session.usage_record","data":{"usage":{"accounting":{"sourceSessionId":"s","usageId":"one"},
        "model":"fixture","inputTokens":100,"outputTokens":10,"cacheReadTokens":30,"cacheWriteTokens":0,
        "cacheDetailsReported":True,"rawPrompt":"private fixture"}}}
    a=tmp_path/"a.jsonl";b=tmp_path/"b.jsonl"
    a.write_text(json.dumps(event)+"\n");b.write_text(json.dumps(event)+"\n")
    result=import_usage([a,b],"s",tmp_path)
    assert result["model_calls"]==1 and result["input_tokens"]==100 and result["cache_read_tokens"]==30
    assert not result["verified_provider_savings"] and "private fixture" not in str(result)
    event["data"]["usage"]["inputTokens"]=101;b.write_text(json.dumps(event)+"\n")
    with pytest.raises(ValueError,match="Conflicting"):import_usage([a,b],"s")
