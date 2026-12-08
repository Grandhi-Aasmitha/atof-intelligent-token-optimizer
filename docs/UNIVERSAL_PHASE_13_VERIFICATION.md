# Phase 13 — simple verification

Pull the branch and restart the updated local launcher:
python scripts/start_atof.py --port 8080.
Open http://127.0.0.1:8080/dashboard and click **Verify ATOF**.
Read all feature statuses and five offline OFF/ON comparisons. The verifier
runs in a separate process, isolated settings, no real model calls and no
test contamination of live analytics.

For live Copilot, complete existing one-time approved setup if necessary,
turn ATOF on and ask a normal supported question. Check Live Copilot evidence,
current timestamp and delivery stage. A recent candidate is not necessarily
correlated to the current prompt. Independent Level 3 requires inspection
of the actual model-facing request where the host exposes it.

Optional host usage: select two completed single-session Copilot host JSONL
journals with session.usage_record events, one OFF and one ON. Same model,
task, workspace, quality checked. No manual session ID or CLI import.
No automatic log discovery or persistence of imported journals. Unsupported
JSON exports and multi-session files are rejected. Missing cache usage stays
unavailable. Operator confirmation is not independent proof of completeness
or equivalence. Host-reported counts are observations, not billed savings.

CLI alternative: python -m atof.phase13_verify --output phase13-verification.json

Phase 13 uses existing heuristic estimates, controlled receiver full prompt
estimates and synthetic quality checks. Model-specific counting, live model
consumption, production Azure deployment and actual provider savings remain
unverified. No Copilot debug setup is required for the offline check.
