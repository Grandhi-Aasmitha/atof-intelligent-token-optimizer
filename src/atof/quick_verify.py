"""Dashboard verification helpers. No automatic host log discovery."""
import json
import subprocess
import sys
from datetime import datetime, timezone
from threading import Lock
from .analytics import history
from .copilot_usage import summarize_usage, digest
from .matched_usage import compare

_lock = Lock()
MAX_JOURNAL_BYTES = 4 * 1024 * 1024

def automated():
    if not _lock.acquire(blocking=False):
        raise RuntimeError("Verification already running")
    try:
        command = ([sys.executable, "verify"] if getattr(sys, "frozen", False)
                   else [sys.executable, "-m", "atof.phase13_verify"])
        proc = subprocess.run(command,
                              capture_output=True, timeout=90, check=False)
        result = json.loads(proc.stdout)
        if proc.returncode not in (0, 1) or result.get("schema") != "atof-phase13/1":
            raise ValueError("Invalid verification output")
        return result
    finally:
        _lock.release()

def live_status():
    now = datetime.now(timezone.utc)
    rows = [r for r in history(200)["records"] if r["agent"] == "copilot" and r["source_kind"] == "agent_tool"]
    def view(r):
        if r is None:
            return None
        try:
            ts = datetime.fromisoformat(r["timestamp_utc"])
            fresh = 0 <= (now-ts).total_seconds() <= 600
        except (ValueError, TypeError):
            fresh = False
        return {"request_id": r["request_id"], "timestamp_utc": r["timestamp_utc"],
                "recent_within_10_minutes": fresh, "native_reason": r["native_reason"],
                "outcome": r["optimization_outcome"], "delivery_stage": r["delivery_stage"],
                "fidelity": r["fidelity_status"], "before": r["before_estimate"], "after": r["after_estimate"],
                "features": [f["id"] for f in r["features"]]}
    latest = rows[0] if rows else None
    candidate = next((r for r in rows if r["optimization_outcome"] == "candidate_generated"), None)
    return {"latest_activity": view(latest), "latest_candidate": view(candidate),
            "model_consumption_verified": False, "provider_savings_verified": False,
            "scope": "Recent is not necessarily correlated to the current prompt."}

def one_journal(text):
    if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_JOURNAL_BYTES:
        raise ValueError("Journal exceeds limit")
    events, sessions = [], set()
    for line in text.splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        if not isinstance(e, dict) or e.get("type") != "session.usage_record":
            continue
        data = e.get("data")
        usage = data.get("usage") if isinstance(data, dict) else None
        account = usage.get("accounting") if isinstance(usage, dict) else None
        session = account.get("sourceSessionId") if isinstance(account, dict) else None
        if not isinstance(session, str) or not session or len(session) > 256:
            raise ValueError("Missing source session ID")
        sessions.add(session)
        events.append(e)
    if len(sessions) != 1:
        raise ValueError("Select a single-session JSONL usage journal")
    session = next(iter(sessions))
    result = summarize_usage(events, session)
    result["usage_ref"] = digest(session)
    result["source"] = "copilot_host_journal"
    return result

def journal_comparison(off, on, *, matched, quality):
    result = compare(one_journal(off), one_journal(on), matched=matched, quality=quality)
    result["measurement_level"] = "HOST_REPORTED_USAGE_OBSERVATIONS"
    result["journal_completeness_verified"] = False
    result["model_consumption_verified"] = False
    return result
