import os
import secrets
import time
from fastapi.testclient import TestClient
import pytest
from atof.enterprise import create_app, origin, sync
from atof.enterprise_policy import effective, store_lease
from atof.control import set_enabled, snapshot
from atof.delivery import policy_enabled


def test_enterprise_roles_policy_and_snapshot(tmp_path):
    admin = secrets.token_urlsafe(32)
    app = create_app(tmp_path / "enterprise.db", admin)
    with TestClient(app, base_url="https://enterprise.test") as c:
        h = {"Authorization": "Bearer " + admin}
        assert c.get("/v1/admin/status").status_code == 401
        assert c.get("http://enterprise.test/v1/admin/status", headers=h).status_code == 403
        assert c.get("/v1/admin/status", headers={**h, "Origin": "https://foreign.test"}).status_code == 403
        assert c.get("/v1/device/policy", headers=h).status_code == 401
        grant = c.post("/v1/admin/devices", headers=h, content=b"")
        assert grant.status_code == 200
        device = grant.json()
        d = {"Authorization": "Bearer " + device["credential"]}
        assert c.get("/v1/admin/status", headers=d).status_code == 403
        assert c.get("/v1/device/policy", headers=d).json()["enabled"] is False
        body = {"expected_revision": 1, "enabled": True, "telemetry": True}
        assert c.put("/v1/admin/policy", headers=d, json=body).status_code == 403
        counts = {"total_requests": 10, "candidate_requests": 3,
                  "estimated_original_tokens": 1000, "estimated_optimized_tokens": 300}
        assert c.post("/v1/device/report", headers=d, json=counts).status_code == 403
        assert c.put("/v1/admin/policy", headers=h, json=body).status_code == 200
        assert c.put("/v1/admin/policy", headers=h, json=body).status_code == 409
        assert c.post("/v1/device/report", headers=d, json={**counts, "prompt": "not allowed"}).status_code == 422
        assert c.post("/v1/device/report", headers=d, json={**counts, "candidate_requests": 11}).status_code == 422
        assert c.post("/v1/device/report", headers=d, json=counts).status_code == 200
        assert c.post("/v1/device/report", headers=d, json=counts).status_code == 429
        data = c.get("/v1/admin/status", headers=h).json()
        assert data["latest_snapshots"][0]["estimated_optimized_tokens"] == 300
        assert data["provider_savings_verified"] is False
        assert device["credential"] not in str(data)
        assert device["credential"].encode() not in (tmp_path / "enterprise.db").read_bytes()
        assert c.put("/v1/admin/policy", headers=h, json={
            "expected_revision": 2, "enabled": False, "telemetry": False}).status_code == 200
        assert c.get("/v1/admin/status", headers=h).json()["latest_snapshots"] == []
        assert c.delete("/v1/admin/devices/" + device["device_id"], headers=h).status_code == 200
        assert c.get("/v1/device/policy", headers=d).status_code == 401


def test_managed_lease_and_local_off(tmp_path, monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB", str(tmp_path / "control.db"))
    monkeypatch.delenv("ATOF_ENTERPRISE_POLICY_FILE", raising=False)
    set_enabled(True)
    assert policy_enabled()
    path = tmp_path / "lease.json"
    monkeypatch.setenv("ATOF_ENTERPRISE_POLICY_FILE", str(path))
    assert not policy_enabled()
    assert snapshot()["local_enabled"] is True and snapshot()["settings"]["enabled"] is False
    lease = {"revision": 2, "enabled": True, "telemetry": False, "expires_at": time.time()+60}
    store_lease(path, lease)
    assert policy_enabled() and snapshot()["enterprise_policy"]["managed"]
    set_enabled(False)
    assert not policy_enabled()
    assert snapshot()["local_enabled"] is False and snapshot()["settings"]["enabled"] is False
    set_enabled(True)
    store_lease(path, {**lease, "enabled": False})
    assert not policy_enabled()
    path.write_text('{"enabled":true}')
    assert not policy_enabled()
    assert effective()["reason"] == "lease_unavailable"
    with pytest.raises(ValueError):
        store_lease(path, {**lease, "expires_at": time.time()-1})
    with pytest.raises(ValueError):
        store_lease(path, {**lease, "expires_at": time.time()+600})
    monkeypatch.delenv("ATOF_ENTERPRISE_POLICY_FILE")
    assert policy_enabled()


def test_sync_and_https_validation(tmp_path, monkeypatch):
    admin = secrets.token_urlsafe(32)
    with TestClient(create_app(tmp_path / "db", admin), base_url="https://enterprise.test") as c:
        grant = c.post("/v1/admin/devices", headers={"Authorization": "Bearer "+admin}, content=b"").json()
        c.headers["Authorization"] = "Bearer "+grant["credential"]
        lease = tmp_path / "lease.json"
        monkeypatch.setenv("ATOF_ENTERPRISE_POLICY_FILE", str(lease))
        assert sync(c, lease)["enabled"] is False
        assert effective()["reason"] == "central_policy"
    for value in ("http://enterprise.test", "https://u:p@enterprise.test", "https://enterprise.test/path",
                  "https://enterprise.test?x=1"):
        with pytest.raises(ValueError):
            origin(value)
    assert origin("https://enterprise.test:8443/") == "https://enterprise.test:8443"
