"""Deterministic Phase 11 acceptance report; no paid provider or IDE calls."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

from .readiness import readiness
from .registry import FeatureRegistry
from .verify_features import verify as verify_features
from .verify_platform import fixtures as text_fixtures, verify as verify_text
from .verify_structured import fixtures as structured_fixtures, verify as verify_structured
from .review_runtime import review

STATUSES = {"PASS_LOCAL", "PASS_INTEGRATION", "PASS_LIVE", "FAILED", "BLOCKED", "NOT_TESTED"}


def _input(task, evidence=(), kind=None):
    return {"synthetic": True, "task": task, "evidence_types": list(evidence),
            "structured_kind": kind, "raw_evidence_included": False}


def _p95(values):
    return sorted(values)[max(0, math.ceil(.95 * len(values)) - 1)] if values else None


def build_report():
    inventory = readiness()
    audit = verify_features()
    text = verify_text(persist=False)
    structured = verify_structured()
    runtime = review()
    inputs, details = {}, {}

    for fid, payload, _ in text_fixtures():
        inputs[fid] = _input(payload["task"], [k for k in payload if k not in ("task", "token_budget")])
    for fid, payload in structured_fixtures():
        inputs[fid] = _input(payload.get("task", "Synthetic structured request"), kind=payload.get("kind"))
    for row in text["results"]:
        details[row["feature"]] = {
            "before": row.get("before"), "after": row.get("after"),
            "fidelity": "PASS_LOCAL" if row.get("fidelity") == "passed" else "FAILED",
            "latency": row.get("duration_ms"), "measurement": "local token estimate",
            "delivery": "local optimizer output; no host acknowledgment",
        }
    for row in structured["results"]:
        details[row["feature"]] = {
            "before": row.get("before"), "after": row.get("after"),
            "fidelity": "PASS_LOCAL" if row.get("passed") else "FAILED",
            "measurement": "local token estimate",
            "delivery": "typed candidate prepared locally; adapter application unverified",
        }
    for row in runtime["results"]:
        details.setdefault(row["feature"], {
            "fidelity": "PASS_LOCAL" if row.get("passed") else "FAILED",
            "measurement": row.get("metric"),
            "delivery": "owned-runtime simulation; no native host delivery",
        })
        inputs.setdefault(row["feature"], _input(
            "Synthetic public troubleshooting fixture used by the owned-runtime preview"))

    checked = {r["id"]: r for r in audit["features"]}
    implementation = {"text_engine": "IMPLEMENTED", "structured_candidate": "PARTIAL",
                      "control": "CONTROL_ONLY", "runtime_required": "NOT_IMPLEMENTED"}
    features = []
    for item in inventory["features"]:
        fid = item["id"]
        result = checked[fid]
        raw = result.get("verification", "blocked")
        status = ("PASS_LOCAL" if raw == "passed" else "FAILED" if raw == "failed"
                  else "BLOCKED" if item["readiness"] == "runtime_required" else "NOT_TESTED")
        native = item["native_copilot_path"].startswith("conditional_mcp")
        features.append({
            "feature_id": fid, "name": item["name"],
            "implementation_available": item["readiness"] != "runtime_required",
            "implementation_status": implementation[item["readiness"]],
            "catalog_implemented": FeatureRegistry().get(fid).implemented,
            "required_runtime_capabilities": item["scope"],
            "supported_ides": (["VS Code (approved MCP)", "IntelliJ IDEA (approved MCP)",
                                "Eclipse (approved MCP)"] if native else ["No verified native IDE delivery"]),
            "supported_assistants": (["GitHub Copilot over configured MCP; automatic host selection unverified"]
                                     if native else ["ATOF-owned runtime only"] if item.get("owned_runtime_preview") else []),
            "test_input": inputs.get(fid) or {"status": "NOT_RUN", "reason": "Required runtime contract is unavailable or no safe fixture is registered"},
            "expected_behavior": "Use authorized evidence; accept only fidelity-valid eligible candidates, otherwise retain original.",
            "actual_behavior": ("Deterministic fixture passed locally; host/provider behavior remains unverified."
                                if status == "PASS_LOCAL" else
                                "No local fixture ran because required runtime/provider contract is absent."
                                if status == "BLOCKED" else
                                "A deterministic fixture failed." if status == "FAILED"
                                else "No direct deterministic fixture is registered."),
            "original_estimated_tokens": details.get(fid, {}).get("before"),
            "optimized_estimated_tokens": details.get(fid, {}).get("after"),
            "fidelity_validation": details.get(fid, {}).get("fidelity", "NOT_TESTED"),
            "context_delivery_status": details.get(fid, {}).get("delivery", "not tested"),
            "model_consumption_status": "NOT_VERIFIED",
            "provider_measurement_availability": ("OWNED_RUNTIME_RECEIPT_CAPABLE_NOT_RUN" if item.get("owned_runtime_preview") else "NOT_EXPOSED_BY_NATIVE_HOST"),
            "test_result": status,
            "verification_scope": result.get("verification_scope", item["scope"]),
            "measurement_scope": details.get(fid, {}).get("measurement", "not measured"),
            "optimization_latency_ms": details.get(fid, {}).get("latency"),
            "blocker": (item["scope"] if status == "BLOCKED" else
                        "Live IDE/provider usage evidence unavailable" if status == "PASS_LOCAL" else
                        "Local assertion failed" if status == "FAILED" else "Direct fixture not registered"),
            "next_action": ("Provide a supported runtime/provider contract" if status == "BLOCKED" else
                            "Run manual IDE acceptance and capture host/provider evidence" if status == "PASS_LOCAL" else
                            "Fix failing assertions and rerun" if status == "FAILED" else
                            "Add a deterministic local fixture"),
        })
    if len(features) != 48:
        raise ValueError(f"Expected 48 catalog features, found {len(features)}")

    counts = {s: sum(f["test_result"] == s for f in features) for s in sorted(STATUSES)}
    latencies = [f["optimization_latency_ms"] for f in features
                 if isinstance(f["optimization_latency_ms"], (int, float))]
    return {
        "schema": "atof-phase11-acceptance/1", "mode": "deterministic_synthetic_local_fixtures",
        "paid_ai_calls": False, "total_features": len(features),
        "implementation_readiness": "PARTIAL", "verification_counts": counts,
        "feature_coverage": {"catalog_total": len(features),
            "locally_verified": counts["PASS_LOCAL"], "blocked": counts["BLOCKED"],
            "not_tested": counts["NOT_TESTED"], "failed": counts["FAILED"]},
        "test_layers": {
            "deterministic_local_fixtures": "PASS" if not counts["FAILED"] else "FAILED",
            "unit_tests": "DEFINED_IN_PYTEST_NOT_RUN_BY_REPORT_COMMAND",
            "integration_tests": "DEFINED_IN_PYTEST_NOT_RUN_BY_REPORT_COMMAND",
            "simulated_host_tests": "DEFINED_IN_PYTEST_NOT_RUN_BY_REPORT_COMMAND",
            "live_host_tests": "PENDING_MANUAL_IDE_ACCEPTANCE",
            "provider_measured_tests": "BLOCKED_UNLESS_HOST_EXPOSES_USAGE"},
        "matched_on_off_comparisons": {"mode": runtime["mode"],
            "trials": runtime.get("matched_rag_trials", []), "provider_usage_verified": False,
            "note": "Offline simulated receipts and AB/BA order only; not actual provider usage."},
        "performance": {"local_optimizer_latency_ms_median": median(latencies) if latencies else None,
            "local_optimizer_latency_ms_p95": _p95(latencies), "throughput_requests_per_second": None,
            "memory_bytes": None, "error_rate": None,
            "acceptance_thresholds": "not configured",
            "scope": "local fixtures only; host concurrency/resource use not measured"},
        "security": {"readiness": "PARTIAL_LOCAL_MCP_CONTROLS",
            "test_paths": ["tests/test_sensitive_guardrails.py", "tests/test_universal_phase10_security.py",
                           "tests/test_universal_phase_audit.py", "tests/test_phase11_e2e.py", "tests/test_native_runtime.py"],
            "enterprise_security_certified": False},
        "packaging": {"workflow_validation": "CONFIGURED_NOT_EXECUTED_BY_THIS_REPORT",
            "targets": ["Windows managed runtime", "VS Code VSIX", "IntelliJ Maven 252",
                        "IntelliJ Maven 263", "Eclipse p2", "STS compatibility pending host verification"],
            "production_release_published": False},
        "live_ide_acceptance": {ide: {"status": "PENDING_MANUAL_ACCEPTANCE",
            "checklist": ["Install matching ATOF package and retain existing Copilot authentication.",
                "Complete one-time approved MCP configuration; enable ATOF.",
                "Use normal Copilot Chat without mentioning ATOF in each prompt.",
                "Record host-selected versus explicitly requested MCP tool use.",
                "Verify candidate, fidelity, delivery stage, notification, and dashboard correlation.",
                "Disable ATOF and confirm normal Copilot continues."]}
            for ide in ("VS Code", "IntelliJ IDEA", "Eclipse", "STS")},
        "release_readiness": {"automated_regression_readiness": "PENDING_CI_RESULT",
            "ide_packaging_readiness": "WORKFLOW_CONFIGURED_BUILD_RESULT_PENDING",
            "live_copilot_integration_readiness": "PENDING_MANUAL_ACCEPTANCE",
            "provider_usage_verification": False, "security_readiness": "PARTIAL",
            "enterprise_production_readiness": "NOT_READY"},
        "native_copilot_verified": False, "provider_savings_verified": False, "features": features,
    }


def render_markdown(report):
    lines = ["# ATOF Phase 11 Acceptance Report", "",
        f"Mode: `{report['mode']}` · Features: {report['total_features']} · Paid AI calls: false",
        "", "## Readiness", "",
        f"- Implementation: {report['implementation_readiness']}",
        f"- PASS_LOCAL: {report['feature_coverage']['locally_verified']}/48",
        f"- Live IDE: {report['release_readiness']['live_copilot_integration_readiness']}",
        "- Provider savings verified: false", "- Enterprise production: NOT_READY", "",
        "## All 48 features", "",
        "| ID | Name | Implementation | Verification | Estimated tokens | Delivery | Blocker / next action |",
        "|---|---|---|---|---:|---|---|"]
    for f in report["features"]:
        before, after = f["original_estimated_tokens"], f["optimized_estimated_tokens"]
        estimate = f"{before} → {after}" if before is not None and after is not None else "—"
        blocker = (f["blocker"] + "; " + f["next_action"]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {f['feature_id']} | {f['name']} | {f['implementation_status']} | "
                     f"{f['test_result']} | {estimate} | {f['context_delivery_status']} | {blocker} |")
    lines += ["", "## Performance", "",
        f"- Local optimizer latency median: {report['performance']['local_optimizer_latency_ms_median']} ms",
        f"- Local optimizer latency p95: {report['performance']['local_optimizer_latency_ms_p95']} ms",
        "- Host throughput, memory, concurrency, and error rate: not measured.",
        "- Provider input/output/cache usage: unavailable unless exposed by host.", "",
        "## Live IDE acceptance", "",
        "Follow the per-IDE JSON checklist. Automatic tool selection, host acceptance, and provider consumption "
        "are not proven by these synthetic tests.", "",
        "## Security and packaging", "",
        f"- Security: {report['security']['readiness']}; enterprise certification: false.",
        f"- Packaging: {report['packaging']['workflow_validation']}. Production release: not published.", ""]
    return "\n".join(lines)


def write_reports(output_dir, report=None):
    report = report or build_report()
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / "phase11-verification.json"
    markdown_path = directory / "phase11-verification.md"
    security_path = directory / "phase11-security-report.md"
    performance_path = directory / "phase11-performance-report.md"
    checklist_path = directory / "phase11-live-ide-checklist.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    security = report["security"]
    security_lines = ["# Phase 11 Security Test Report", "",
        f"Readiness: {security['readiness']}", "",
        "This is a single-user local security boundary, not enterprise security certification.",
        "The test suite uses synthetic secrets. No production credentials or source evidence are included.", "",
        "## Covered test modules", ""] + [f"- {path}" for path in security["test_paths"]]
    security_lines += ["", "## Remaining gates", "",
        "- Secure legacy API, stdio, native and owned adapter authorization consistently.",
        "- Test Windows junction/reparse races and per-user isolation on a live Windows host.",
        "- Complete authorization-gated native event streaming and cross-IDE notifications.",
        "- Verify dependency and secret scan results from completed CI workflows.",
        "- Enterprise identity, TLS, cross-user isolation, retention and production certification remain pending.", ""]
    security_path.write_text("\n".join(security_lines), encoding="utf-8")
    perf = report["performance"]
    reductions = [f for f in report["features"] if f["original_estimated_tokens"] is not None]
    performance_lines = ["# Phase 11 Performance Test Report", "",
        f"Scope: {perf['scope']}", "",
        f"- Local optimization latency median: {perf['local_optimizer_latency_ms_median']} ms",
        f"- Local optimization latency p95: {perf['local_optimizer_latency_ms_p95']} ms",
        f"- Throughput: {perf['throughput_requests_per_second']}",
        f"- Memory: {perf['memory_bytes']}",
        f"- Error rate: {perf['error_rate']}",
        f"- Acceptance thresholds: {perf['acceptance_thresholds']}",
        "- Candidate/token reductions are local estimates listed in the feature report.",
        "- Host concurrency, throughput, memory, reconnect, and reliability metrics were not measured.", "",
        "| Feature | Original estimated tokens | Optimized estimated tokens |",
        "|---|---:|---:|"]
    performance_lines += [f"| {f['feature_id']} | {f['original_estimated_tokens']} | {f['optimized_estimated_tokens']} |"
                          for f in reductions]
    performance_lines.append("")
    performance_path.write_text("\n".join(performance_lines), encoding="utf-8")
    checklist_lines = ["# Live IDE Acceptance Checklist", "",
        "No live IDE acceptance was performed by the synthetic test run. Complete the steps for each listed IDE.", ""]
    for ide, entry in report["live_ide_acceptance"].items():
        checklist_lines += [f"## {ide}", "", f"Status: {entry['status']}", ""]
        checklist_lines += [f"{i}. {item}" for i, item in enumerate(entry["checklist"], 1)]
        checklist_lines.append("")
    checklist_path.write_text("\n".join(checklist_lines), encoding="utf-8")
    return json_path, markdown_path, security_path, performance_path, checklist_path

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="phase11-out")
    args = parser.parse_args(argv)
    report = build_report()
    paths = write_reports(args.output_dir, report)
    print(json.dumps({"total_features": report["total_features"],
        "verification_counts": report["verification_counts"], "reports": [str(p) for p in paths],
        "provider_savings_verified": False, "live_copilot_verified": False}, indent=2))
    return 1 if report["verification_counts"]["FAILED"] or report["total_features"] != 48 else 0


if __name__ == "__main__":
    raise SystemExit(main())
