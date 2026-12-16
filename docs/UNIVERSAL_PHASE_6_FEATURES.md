# Phase 6 — Feature implementation and verification (0.15.0)

The canonical catalog still contains 48 features. This phase adds two
caller-owned structured optimizers, not new native Copilot hooks:

- advanced.tool_clearing: caller provides explicitly optional, retrievable
  result IDs and a complete dependency set (allowed_ids). Only retrievable,
  optional, unprotected items may be dropped. There is no deletion from
  existing model history, and no ability to re-fetch on behalf of Copilot.
- agent.tool_call: caller explicitly certifies a read-only/idempotent batch
  and supplies complete canonical tool identity/argument representations.
  With deduplication enabled and a dependency list, exact duplicate optional
  unprotected calls may be removed from the proposed plan. The caller receives
  an ID fan-out map. ATOF never executes these calls or asserts avoided calls.

Both require explicit authorization and respect global and request OFF.
Generic token-budget pruning is disabled for these two kinds so it cannot
remove nonretrievable or differently parameterized entries. Required items,
task text, protected dependencies and retained order are preserved. No
extra storage of evidence, provider submission or new login.

Readiness: 7 text engines, 14 typed structured candidates, 7 controls and
20 runtime-required features (4 of the latter have owned runtime previews).
The seven text engines use existing evidence-based paths; only conditional
MCP retrieval and supported VS Code hooks can deliver selected native
Copilot evidence. Not all seven are native. Four runtime previews cover
typed fact compaction, provider cache receipts, scoped response cache,
and output-budget controls. These remain limited to owned application paths.
The remaining 16 need runtime capabilities, evaluation or permission not
established in this project. No claim of 48 live features.

Run the new offline audit: python -m atof.verify_features.
It reports all 48 entries, local verification scope and blocked reasons:
expected 32 passed (7 text + 14 structured + 7 controls + 4 previews),
16 blocked and zero failed. These are deterministic fixtures or simulated
runtime tests, not 32 native optimizers or provider savings. The audit uses
an isolated temporary database for its analytics check. No paid calls.
Run python -m pytest -q for regression tests. The existing readiness API
GET /v1/features/readiness includes each feature's native Copilot path.
The dashboard shows scope and owned preview labels for the grouped catalog.
The existing POST /v1/structured/optimize endpoint accepts the new typed
kinds with X-ATOF-Structured: 1, explicit authorization, and local access.

Example of tool-result clearing:
{
  "task":"Explain the current result",
  "kind":"tool_results",
  "authorized":true,
  "allow_pruning":true,
  "allowed_ids":["current"],
  "retrievable_ids":["old"],
  "items":[{"id":"current","text":"Required current evidence"},
           {"id":"old","text":"Old optional retrievable result","optional":true}]
}

Example of tool-call plan deduplication:
{
  "task":"Review the source",
  "kind":"tool_calls",
  "authorized":true,
  "allow_deduplication":true,
  "idempotent_batch":true,
  "allowed_ids":["first"],
  "items":[{"id":"first","text":"read_file:src/app.py;scope=approved-read"},
           {"id":"duplicate","text":"read_file:src/app.py;scope=approved-read","optional":true}]
}

The caller is responsible for accurately describing dependencies, permissions,
idempotence, scope and freshness. Never use these plan candidates for
side-effecting tool calls, or remove evidence the current model still needs.
Native Copilot lacks a verified general history or call-plan replacement
contract; these features are not wired into its normal prompt path.

Use the same managed Windows runtime and matching VS Code / IntelliJ
packages, version 0.15.0; both IntelliJ Maven profiles are preserved.
Phase 7 will further refine runtime eligibility and strategy execution.
