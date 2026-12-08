"""Synthetic local end-to-end transport acceptance, not live Copilot evidence."""
import json

from fastapi.testclient import TestClient

from atof.control import set_enabled
from atof.monitoring import approve as approve_monitoring
from atof.universal import create_app
from atof.universal_security import Registry


def test_registered_mcp_to_optimization_ack_notification_and_dashboard(tmp_path, monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB", str(tmp_path / "control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB", str(tmp_path / "analytics.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED", "1")
    set_enabled(True)

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    original = "heartbeat ok\n" * 150 + "RuntimeError: database unavailable"
    (workspace / "application.log").write_text(original, encoding="utf-8")

    registry = Registry(tmp_path / "registry" / "clients.sqlite3")
    credential = registry.approve("phase11-vscode", "vscode", workspace, ["application.log"])
    headers = {
        "Authorization": "Bearer " + credential,
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-11-25",
    }
    client = TestClient(create_app(registry), base_url="http://127.0.0.1:8080",
                        client=("127.0.0.1", 43100))
    monitor = "/v1/universal/events?once=true"

    assert client.get(monitor).status_code == 401
    assert client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-11-25"},
    }).status_code == 200
    tools = client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {},
    }).json()["result"]["tools"]
    assert "atof_read_context" in {tool["name"] for tool in tools}

    result = client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "atof_read_context", "arguments": {
            "task": "Analyze error diagnostics", "kind": "error_output",
            "paths": ["application.log"],
        }},
    })
    assert result.status_code == 200
    text = result.json()["result"]["content"][0]["text"]
    assert "RuntimeError: database unavailable" in text
    assert len(text) < len(original)
    request_id = result.headers["X-ATOF-Handoff-Request"]
    challenge = result.headers["X-ATOF-Handoff-Challenge"]

    activity = registry.client_activity("phase11-vscode")
    assert activity["latest_candidate"]["request_id"] == request_id
    assert activity["latest_candidate"]["delivery_stage"] == "server_candidate_prepared"

    acknowledgment = client.post("/v1/universal/handoff",
        headers={"Authorization": "Bearer " + credential},
        json={"request_id": request_id, "challenge": challenge})
    assert acknowledgment.status_code == 200
    assert acknowledgment.json()["model_consumption_verified"] is False

    monitor_key = approve_monitoring(registry)
    events = client.get(monitor, headers={"Authorization": "Bearer " + monitor_key})
    decoded = [json.loads(line[6:]) for line in events.text.splitlines() if line.startswith("data: ")]
    assert any(event["event"] == "candidate_returned" and event["request_id"] == request_id for event in decoded)
    emitted = [event for event in decoded if event["event"] == "adapter_output_emitted"]
    assert len(emitted) == 1 and emitted[0]["request_id"] == request_id
    assert all(event["model_consumption_verified"] is False for event in decoded)

    dashboard = client.get("/v1/universal/clients/phase11-vscode/activity")
    assert dashboard.status_code == 200
    assert dashboard.json()["latest_candidate"]["delivery_stage"] == "adapter_output_emitted"
    assert dashboard.json()["model_consumption_verified"] is False

    set_enabled(False)
    disabled = client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": "atof_read_context", "arguments": {
            "task": "Analyze error diagnostics", "kind": "error_output",
            "paths": ["application.log"],
        }},
    })
    assert "OFF" in disabled.json()["result"]["content"][0]["text"]
    assert registry.client_activity("phase11-vscode")["retained_skips"] >= 1
    client.close()
