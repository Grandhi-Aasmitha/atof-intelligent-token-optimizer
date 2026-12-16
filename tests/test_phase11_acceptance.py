from atof.phase11_acceptance import STATUSES, build_report, write_reports


def test_phase11_report_covers_catalog_without_live_claims():
    report = build_report()
    assert report["total_features"] == len(report["features"]) == 48
    assert set(report["verification_counts"]) == STATUSES
    assert sum(report["verification_counts"].values()) == 48
    required = {
        "feature_id", "name", "implementation_available", "implementation_status",
        "required_runtime_capabilities", "supported_ides", "supported_assistants",
        "test_input", "expected_behavior", "actual_behavior",
        "original_estimated_tokens", "optimized_estimated_tokens", "fidelity_validation",
        "context_delivery_status", "model_consumption_status",
        "provider_measurement_availability", "test_result", "blocker", "next_action",
    }
    for row in report["features"]:
        assert required.issubset(row)
        assert row["test_result"] in STATUSES
        assert row["model_consumption_status"] == "NOT_VERIFIED"
    assert report["native_copilot_verified"] is False
    assert report["provider_savings_verified"] is False
    assert report["release_readiness"]["enterprise_production_readiness"] == "NOT_READY"


def test_phase11_report_writes_all_deliverables(tmp_path):
    report = build_report()
    paths = write_reports(tmp_path, report)
    assert len(paths) == 5
    assert all(path.is_file() for path in paths)
    assert '"provider_savings_verified": false' in paths[0].read_text(encoding="utf-8")
    assert "ATOF Phase 11 Acceptance Report" in paths[1].read_text(encoding="utf-8")
    assert "Remaining gates" in paths[2].read_text(encoding="utf-8")
    assert "not measured" in paths[3].read_text(encoding="utf-8")
    assert "VS Code" in paths[4].read_text(encoding="utf-8")
