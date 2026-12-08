import json

import pytest

from atof.review_runtime import OwnedRuntime, Receipt
from atof.sensitive import contains_sensitive
from atof.universal import create_app
from atof.universal_security import Registry
from fastapi.testclient import TestClient
from atof.api import app


JWT = "eyJhbGciOiJIUzI1NiJ9" + ".eyJzdWIiOiJmaXh0dXJlIn0" + ".fake_signature_fixture"
DATABASE_URL = "postgresql://fixture:samplepass@localhost/db"


@pytest.mark.parametrize("value", [
    JWT, DATABASE_URL, "password=fixture_value",
    "-----BEGIN PRIVATE KEY-----", "ASIA" + "A" * 16,
])
def test_sensitive_indicators(value):
    assert contains_sensitive(value)


def test_sensitive_approved_evidence_and_task_are_not_returned(tmp_path, monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB", str(tmp_path / "control.db"))
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "trace.log").write_text(DATABASE_URL, encoding="utf-8")
    (root / "safe.log").write_text("ordinary error", encoding="utf-8")
    registry = Registry(tmp_path / "clients.db")
    token = registry.approve("test", "vscode", root, ["trace.log", "safe.log"])
    client = TestClient(create_app(registry), base_url="http://127.0.0.1:8080",
                        client=("127.0.0.1", 12345))
    headers = {"Authorization": "Bearer " + token,
               "Accept": "application/json, text/event-stream"}

    def call(task, path):
        response = client.post("/mcp", headers=headers, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "atof_read_context", "arguments": {
                "task": task, "kind": "error_output", "paths": [path]}}})
        assert response.status_code == 200
        assert response.json()["result"]["isError"]
        return response.text

    assert DATABASE_URL not in call("Explain the error", "trace.log")
    assert JWT not in call(JWT, "safe.log")
    assert JWT not in json.dumps(registry.status())
    assert DATABASE_URL not in json.dumps(registry.status())
    assert JWT.encode() not in registry.path.read_bytes()
    assert DATABASE_URL.encode() not in registry.path.read_bytes()


def test_sensitive_inputs_and_answers_are_not_cached():
    bodies = []
    answer = ["safe answer"]

    def sender(body):
        bodies.append(body)
        return Receipt(answer[0], 10, 5, None, "fixture")

    runtime = OwnedRuntime(sender, "fixture", "scope", policy=lambda: True)
    options = dict(cacheable=True, revision="v1", required=("answer",), prompt_cache=True)
    for _ in range(2):
        assert not runtime.ask("question", JWT, prefix="instructions", **options)["cache_hit"]
    assert all("prompt_cache_key" not in body for body in bodies)
    assert not runtime.cache
    answer[0] = "answer " + DATABASE_URL
    for _ in range(2):
        assert not runtime.ask("question", "ordinary evidence", **options)["cache_hit"]
    assert not runtime.cache
    answer[0] = "safe answer"
    assert not runtime.ask("question", "ordinary evidence", **options)["cache_hit"]
    assert runtime.ask("question", "ordinary evidence", **options)["cache_hit"]


@pytest.mark.parametrize("task,content", [
    ("Explain error", DATABASE_URL),
    (JWT, "RuntimeError: example"),
])
def test_vscode_tool_rejects_sensitive_input_without_history(task, content, tmp_path, monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB", str(tmp_path / "control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB", str(tmp_path / "analytics.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED", "1")
    client = TestClient(app, base_url="http://127.0.0.1:8080")
    response = client.post("/v1/integrations/vscode-chat/optimize",
                           json={"task": task, "error_output": content},
                           headers={"X-ATOF-Adapter": "1"})
    assert response.status_code == 403
    assert JWT not in response.text and DATABASE_URL not in response.text
    assert not (tmp_path / "analytics.db").exists()
