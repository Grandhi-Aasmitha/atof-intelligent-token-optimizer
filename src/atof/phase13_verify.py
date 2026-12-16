"""One-command Phase 13 verification; run in a dedicated process."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
from .verify_features import verify
from .detection import verify_detection
from .premodel import compare, fixture, LocalReceiptReceiver
from .benchmark import benchmark, SyntheticProvider

def run():
    with TemporaryDirectory(prefix="atof-phase13-") as root:
        env = {"ATOF_CONTROL_DB": str(Path(root)/"control.db"),
               "ATOF_ANALYTICS_DB": str(Path(root)/"analytics.db"),
               "ATOF_ANALYTICS_ENABLED": "0", "ATOF_ENTERPRISE_POLICY_FILE": ""}
        with patch.dict(os.environ, env):
            audit = verify()
            detection = verify_detection()
            trials = []
            for order in ("AB", "BA", "AB", "BA", "AB"):
                start = perf_counter()
                r = compare(fixture(), LocalReceiptReceiver(), authorized=True, order=order, persist=False)
                good = bool(r["complete"] and r["full_prompt_estimated_reduction"] > 0
                            and not r["off"]["report"]["executed_features"]
                            and r["on"]["report"]["executed_features"] == ["coding.error_context"]
                            and r["on"]["report"]["fidelity_status"] == "passed"
                            and r["off"]["delivery"]["receiver_sha256"] != r["on"]["delivery"]["receiver_sha256"])
                trials.append({"order": order, "passed": good, "before": r["full_prompt_before"],
                               "after": r["full_prompt_after"], "reduction_percent": r["full_prompt_estimated_reduction_percent"],
                               "elapsed_ms": round((perf_counter()-start)*1000, 3)})
            simulated = benchmark(fixture(), SyntheticProvider(), required_terms=("database unavailable",))
    counts = audit["verification_counts"]
    local_ok = (audit["total"] == 48 and counts["failed"] == 0 and detection["passed"] == detection["total"]
                and all(t["passed"] for t in trials) and simulated["status"] == "completed"
                and simulated["quality_gate_passed"] and not simulated["provider_usage_measured"])
    return {
        "schema": "atof-phase13/1", "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "status": "PASS_LOCAL" if local_ok else "FAILED", "features": counts, "total_features": audit["total"],
        "feature_checks": [{"id": x["id"], "name": x["name"], "status": x["verification"],
                            "scope": x["verification_scope"]} for x in audit["features"]],
        "detection": {"passed": detection["passed"], "total": detection["total"], "results": detection["results"]},
        "matched_trials": trials, "median_estimated_reduction_percent": median(t["reduction_percent"] for t in trials) if all(t["reduction_percent"] is not None for t in trials) else None,
        "median_local_pair_elapsed_ms": median(t["elapsed_ms"] for t in trials),
        "levels": {"1": "PASS_LOCAL" if local_ok else "FAILED",
                   "2": "PASS_CONTROLLED_RECEIVER" if all(t["passed"] for t in trials) else "FAILED",
                   "3": "NOT_VERIFIED_LIVE", "4": "NOT_VERIFIED_PROVIDER"},
        "synthetic_quality_gate_passed": simulated.get("quality_gate_passed", False),
        "model_calls": 0, "paid_calls": False, "measurement_method": "local_heuristic_estimate",
        "model_consumption_verified": False, "provider_savings_verified": False,
        "actual_provider_tokens_saved": None,
        "scope": "Synthetic fixtures and offline receiver; not native Copilot or billed usage."
    }

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path)
    args = p.parse_args(argv)
    report = run()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "PASS_LOCAL" else 1

if __name__ == "__main__":
    raise SystemExit(main())
