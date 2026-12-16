# Phase 7 — Dynamic feature selection and execution (0.16.0)

Extend the existing analyzer, registry, planner and orchestrator rather than
introducing an agent, duplicate engine or new model call. The 48 registered
features retain the Phase 6 readiness levels: 7 text engines, 14 structured
candidates, 7 controls and 20 runtime-dependent entries (4 owned previews).

## Text request decision path

1. Classify task intent and measure supplied evidence slots with the local
   heuristic estimator. Classify workload size (not semantic difficulty).
   Task hints are not evidence or authorization.
2. Reject unsupported transport, global/request OFF, missing evidence and
   explicit exact-reproduction requests; an override cannot bypass these.
3. Rank eligible registered engines by task-pattern match, bounded evidence
   size tier (over 256/2000 estimated tokens), then engine priority and ID.
   Dependencies retain topological order. These scores are not predictions
   of provider savings or learned model routing.
4. Select at most one strategy per evidence slot; enforce conflicts,
   dependencies and max_optimizers. A skipped or rejected planned strategy
   is not automatically replaced by a conflicting strategy in this phase.
5. Execute on a deep copy of the request. Verify independently estimated
   reduction and UTF-8 byte reduction per slot and composed payload,
   plus existing fidelity validators. Retain untouched or failed evidence.
6. Recheck shared ON/OFF immediately before returning a reducing candidate
   through the service. A later concurrent change cannot recall a sent payload.
7. Return plan metadata (selection_policy), applied features and skip/failure
   diagnostics separately. No raw task or evidence in added plan metadata.

GET/POST behavior of existing APIs is unchanged. POST /v1/detect is
read-only, no engine execution or analytics recording. Its response includes
selection_policy (version, size heuristic, preservation requirement,
max_optimizers and per-slot estimated counts). POST /v1/optimize returns
report.selection_policy, applied decisions and diagnostic_decisions.
For explicit structured kinds, the existing typed eligibility and safeguards
remain separate; the text planner does not invent history, tool plans, model
settings or permissions. Existing native adapters continue to select only
within their supported evidence contracts. A native hook without a correlated
user task cannot enforce exact-reproduction intent that it did not receive.

## Verification

Run python -m atof.detection, python -m atof.verify_features and
python -m pytest -q. CI verifies seven unforced text-engine fixtures and the
Phase 6 48-feature audit. New regression tests check intent/size ranking,
exact-reproduction protection, no evidence, OFF, unsupported adapters,
slot conflicts, malicious/incorrect engine estimates, request isolation,
and late policy recheck. All tests use local synthetic evidence, no paid calls.

Upgrade the shared runtime and matching IDE packages to 0.16.0. IntelliJ
Maven profiles 252 and 263 are retained. No new login, model or user-facing
optimization command is required for supported paths. Live normal Copilot
invocation and provider usage remain unverified; Phase 8 addresses delivery.
