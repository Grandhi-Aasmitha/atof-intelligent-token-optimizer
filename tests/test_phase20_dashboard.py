import csv
import io

from fastapi.testclient import TestClient

from atof.api import app
from atof.service import optimize
from atof.models import OptimizeRequest
from atof.analytics import record


def test_local_report_filters_paginates_and_exports_metadata(monkeypatch, tmp_path):
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED", "1")
    monkeypatch.setenv("ATOF_ANALYTICS_DB", str(tmp_path / "analytics.sqlite"))
    client = TestClient(app, base_url="http://127.0.0.1:8080")
    response = optimize(OptimizeRequest(task="Inspect error", error_output="heartbeat ok\n" * 140 + "RuntimeError: issue"))
    assert record(response)
    live = client.get("/v1/analytics/report?source_kind=local_api")
    assert live.status_code == 200
    assert live.json()["scope"]["matching"] == 1
    assert live.json()["candidate_requests"] == 1
    assert live.json()["estimated_tokens_removed"] is not None
    assert "provider_savings_verified" in live.json()
    page = client.get("/v1/analytics/report?limit=1&offset=1")
    assert page.json()["scope"]["returned"] == 0
    payload = client.get("/v1/analytics/export?format=json").json()
    assert payload["schema"] == "atof-local-report/1"
    assert not ({"native_session_ref", "native_workspace_ref", "native_turn_ref"} & payload["records"][0].keys())
    csv_response = client.get("/v1/analytics/export?format=csv")
    assert csv_response.status_code == 200
    assert "request_id" in next(csv.reader(io.StringIO(csv_response.text)))
    from atof.analytics import connect
    with connect(tmp_path / "analytics.sqlite") as db:
        db.execute("UPDATE request_metrics SET agent=?", ("=1+1",))
    exported_row = next(csv.DictReader(io.StringIO(client.get("/v1/analytics/export?format=csv").text)))
    assert exported_row["agent"] == "'=1+1"
    assert client.get("/v1/analytics/export?format=xml").status_code == 400
    assert client.get("/v1/analytics/report?start=9999-01-01&end=9999-01-02").json()["scope"]["matching"] == 0


def test_local_report_rejects_non_loopback(monkeypatch, tmp_path):
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED", "1")
    monkeypatch.setenv("ATOF_ANALYTICS_DB", str(tmp_path / "analytics.sqlite"))
    client = TestClient(app, base_url="http://example.com")
    assert client.get("/v1/analytics/report").status_code == 403
    assert client.get("/v1/analytics/export").status_code == 403


def test_report_provenance_separates_live_from_diagnostics(monkeypatch, tmp_path):
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED", "1")
    monkeypatch.setenv("ATOF_ANALYTICS_DB", str(tmp_path / "analytics.sqlite"))
    for source in ("agent_tool", "developer_test"):
        response = optimize(OptimizeRequest(task="Inspect error", error_output="heartbeat ok\n" * 140 + "RuntimeError: issue"), source_kind=source)
        assert record(response)
    client = TestClient(app, base_url="http://127.0.0.1:8080")
    live = client.get("/v1/analytics/report?source_kind=agent_tool").json()
    diagnostics = client.get("/v1/analytics/report?source_kind=developer_test").json()
    assert live["scope"]["matching"] == diagnostics["scope"]["matching"] == 1
    assert live["records"][0]["source_kind"] == "agent_tool"
    assert diagnostics["records"][0]["source_kind"] == "developer_test"


def test_mcp_surface_attribution_and_filter(monkeypatch, tmp_path):
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED", "1")
    monkeypatch.setenv("ATOF_ANALYTICS_DB", str(tmp_path / "analytics.sqlite"))
    response = optimize(OptimizeRequest(agent="codex", task="Inspect error", error_output="RuntimeError: issue"), source_kind="agent_tool", record_metrics=False)
    assert record(response, client_surface="codex_cli")
    client = TestClient(app, base_url="http://127.0.0.1:8080")
    report = client.get("/v1/analytics/report?agent=codex&ide=codex_cli&source_kind=agent_tool").json()
    assert report["scope"]["matching"] == 1
    assert report["requests_by_ide"] == {"codex_cli": 1}
    assert client.get("/v1/analytics/report?ide=not-a-surface").status_code == 400
