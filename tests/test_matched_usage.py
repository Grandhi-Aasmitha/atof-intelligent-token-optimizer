import pytest
from atof.telemetry.matched_usage import compare

def test_usage_comparison_not_billing_claim():
    a={"usage_ref":"a","source":"copilot_host_journal","models":["m"],"input_tokens":100,"output_tokens":20,"model_calls":2,"cache_read_tokens":10}
    b={**a,"usage_ref":"b","input_tokens":60,"output_tokens":22,"cache_read_tokens":None}
    r=compare(a,b,matched=True,quality=True)
    assert r["total_token_difference"]==38 and r["on"]["cache_read_tokens"] is None
    assert not r["provider_savings_verified"]
    with pytest.raises(ValueError):compare(a,b)
    with pytest.raises(ValueError):compare(a,a,matched=True,quality=True)
    with pytest.raises(ValueError):compare(a,{**b,"models":["different"]},matched=True,quality=True)
    with pytest.raises(ValueError):compare(a,{**b,"unidentified_usage_records":1},matched=True,quality=True)
