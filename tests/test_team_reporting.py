import json
import sqlite3
from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

import pytest

from atof import team_reporting as tr


@pytest.fixture
def reporting_db(tmp_path, monkeypatch):
    control = tmp_path / "control.db"
    analytics = tmp_path / "analytics.db"
    monkeypatch.setattr(tr, "_db_path", lambda: control)
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED", "1")
    from atof import analytics as store
    monkeypatch.setattr(store, "db_path", lambda: analytics)
    return analytics


def opt_in():
    tr.save_settings({"enabled": True, "period": "weekly", "mode": "manual", "frequency": "manual"})


def test_reporting_disabled_by_default_and_upload_stays_blocked(reporting_db):
    state = tr.settings()
    assert state["enabled"] is False
    assert state["mode"] == "manual"
    assert state["automatic_upload_status"] == "BLOCKED"
    with pytest.raises(PermissionError):
        tr.generate_report()


def test_approved_sharepoint_destination_requires_exact_admin_allowlist(reporting_db, monkeypatch):
    url = "https://tenant.sharepoint.com/sites/engineering"
    monkeypatch.setenv("ATOF_APPROVED_SHAREPOINT_URLS", url)
    assert tr.save_settings({"sharepoint_url": url})["sharepoint_url"] == url
    for invalid in ("https://tenant.sharepoint.com.evil.test/sites/engineering", url + "?token=secret", "http://tenant.sharepoint.com/sites/engineering"):
        with pytest.raises(ValueError):
            tr.save_settings({"sharepoint_url": invalid})


def test_full_period_sql_aggregation_exceeds_dashboard_page_limit(reporting_db):
    opt_in()
    start, end = tr._period("weekly")
    from atof.analytics import connect
    with connect(reporting_db) as db:
        for i in range(205):
            request_id = f"r{i}"
            ts = (start + timedelta(minutes=i)).isoformat().replace("+00:00", "Z")
            db.execute("INSERT INTO request_metrics VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (request_id, ts, "copilot", "code", "vscode_chat_tool", "candidate_generated",
                        "PASS_LOCAL", 100, 80, 20, 20.0, 1.0, None, "[]"))
            db.execute("INSERT INTO request_provenance(request_id,source_kind,client_surface) VALUES (?,?,?)",
                       (request_id, "agent_tool", "vscode"))
    report = tr.generate_report(period="weekly", end=end)
    assert report["request_statistics"]["total_recorded_requests"] == 205
    assert report["report_coverage"]["matching_records"] == 205
    assert sum(day["requests"] for day in report["daily_trends"].values()) == 205
    assert report["actual_provider_usage"]["tokens_saved"] is None
    assert report["verification_levels"]["provider_savings_verified"] is False
    aggregate = tr.aggregate_reports([report])
    assert aggregate["team_analytics"]["agent_statistics"]["copilot"]["requests"] == 205
    assert aggregate["team_analytics"]["request_statistics"]["reducing_candidates"] == 205


def test_manual_submission_requires_confirmation_and_current_report(reporting_db, monkeypatch):
    url = "https://tenant.sharepoint.com/sites/team"
    monkeypatch.setenv("ATOF_APPROVED_SHAREPOINT_URLS", url)
    opt_in()
    tr.save_settings({"sharepoint_url": url})
    report = tr.generate_report()
    with pytest.raises(ValueError):
        tr.record_manual_submission(report["report_id"], confirmed=False)
    assert tr.record_manual_submission(report["report_id"], confirmed=True)["submission_state"] == "USER_CONFIRMED"


def test_aggregate_deduplicates_and_excludes_conflicting_same_key(reporting_db):
    opt_in()
    report = tr.generate_report()
    repeated_export = json.loads(json.dumps(report))
    repeated_export["generated_at_utc"] = "2026-12-01T00:00:00Z"
    conflict = json.loads(json.dumps(report))
    conflict["atof_version"] = "0.19.0"
    result = tr.aggregate_reports([report, repeated_export, conflict])
    assert result["data_quality"]["reports_accepted"] == 0
    assert result["duplicate_indices"] == [1]
    assert result["conflicting_indices"] == [0, 2]
    assert result["data_quality"]["requests"] == 0


def test_overlapping_daily_and_weekly_reports_from_one_install_are_excluded(reporting_db):
    opt_in()
    weekly = tr.generate_report()
    daily = json.loads(json.dumps(weekly))
    end = tr.datetime.fromisoformat(weekly["reporting_period"]["start_utc"].replace("Z", "+00:00")) + timedelta(days=2)
    start = end - timedelta(days=1)
    daily["reporting_period"] = {"start_utc": tr._iso(start), "end_utc": tr._iso(end), "period": "daily", "closed": True}
    raw_key = f"{daily['installation_id']}|{daily['reporting_period']['start_utc']}|{daily['reporting_period']['end_utc']}|live_agent_only"
    daily["report_key"] = str(uuid5(NAMESPACE_URL, "atof-team-report-key:" + raw_key))
    daily["report_id"] = str(uuid5(NAMESPACE_URL, "atof-team-report:" + raw_key))
    result = tr.aggregate_reports([weekly, daily])
    assert result["overlap_indices"] == [0, 1]
    assert result["data_quality"]["reports_accepted"] == 0


def test_invalid_report_key_is_rejected(reporting_db):
    opt_in()
    report = tr.generate_report()
    report["report_key"] = "invalid"
    with pytest.raises(ValueError):
        tr.validate_report(report)


def test_local_api_opt_in_generate_and_exports(reporting_db, tmp_path, monkeypatch):
    import io
    import zipfile
    from fastapi.testclient import TestClient
    from atof.api import app
    client = TestClient(app, base_url="http://127.0.0.1")
    assert client.get("/v1/team-report/settings").status_code == 200
    denied = client.put("/v1/team-report/settings", json={"enabled": True})
    assert denied.status_code == 403
    headers = {"X-ATOF-Control": "1"}
    assert client.put("/v1/team-report/settings", json={"enabled": True}, headers=headers).status_code == 200
    report = client.post("/v1/team-report/generate", headers=headers).json()
    assert tr.validate_report(report)["schema"] == tr.SCHEMA
    assert client.get("/v1/team-report/export?format=json").status_code == 200
    csv_response = client.get("/v1/team-report/export?format=csv")
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(csv_response.content)) as bundle:
        assert "provider_usage.csv" in bundle.namelist()
        assert "tokens_saved" in bundle.read("provider_usage.csv").decode("utf-8")
    assert client.put("/v1/team-report/settings", json={"mode": "automatic"}, headers=headers).status_code == 400
