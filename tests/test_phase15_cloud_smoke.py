import secrets
import pytest
from fastapi.testclient import TestClient
from atof.cloud_api import create_app
from atof.cloud_smoke import check, origin
from atof.control import set_enabled

def test_cloud_smoke_pass_and_off_failure(tmp_path,monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.delenv("ATOF_ENTERPRISE_POLICY_FILE",raising=False)
    set_enabled(True)
    token=secrets.token_urlsafe(32)
    with TestClient(create_app(token)) as client:
        result=check(client,token)
        assert result["status"]=="PASS"
        assert len(result["checks"])==12
        assert all(result["checks"].values())
        assert result["estimated_tokens_saved"]>0
        assert not result["provider_savings_verified"]
        set_enabled(False)
        result=check(client,token)
        assert result["status"]=="FAIL"
        assert not result["checks"]["candidate_fidelity"]

def test_cloud_smoke_origins():
    assert origin("https://atof.example.org/")=="https://atof.example.org"
    assert origin("http://127.0.0.1:8082",allow_loopback_http=True)=="http://127.0.0.1:8082"
    for bad in ("http://atof.example.org","https://u:p@atof.example.org","https://atof.example.org/path","https://atof.example.org?x=1"):
        with pytest.raises(ValueError):
            origin(bad,allow_loopback_http=True)
