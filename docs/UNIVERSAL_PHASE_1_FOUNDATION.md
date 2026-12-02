# Universal Phase 1 — Consolidation and regression baseline

Base: feature/phase-1-foundation at 85cd241b0c1012f1fb9240c3672d89d53f794920.
Development branch: feature/universal-phase-1-consolidation.

## Scope

Reuse all existing catalog entries, registered engines, control store, authorization,
MCP bridges, native hook contracts, dashboard, plugin identities and build tools.
No changes to supported IDE APIs, user onboarding, Copilot login, or provider routing.
No changes to the original branch or main.

## Code boundaries

- registry.py / catalog/features.json: single canonical catalog.
- engines/registry.py, analyzer.py, planner.py, orchestrator.py, service.py:
  single text optimization pipeline.
- control.py and delivery.py: global policy, final reducing-wire validation,
  and common accepted/rejected reporting. The new finalize helper is used by
  the universal MCP read path, both native hook replacements, and the application
  preparation path. Each adapter retains its existing envelope and trust boundary.
- universal_security.py / universal_onboard.py / universal_bridge.py:
  authorized local project retrieval and transport; no independent engine.
- ide/vscode, ide/intellij, ide/eclipse: UI, consent and native integration adapters.
- adapters.py and codex_gateway.py: existing owned/legacy paths kept intact.
  They already use the common choose guard; their distinct evidence versus
  complete-wire estimates are not silently redefined in this phase.
- analytics.py / feature_state.py: metadata and candidate measurements,
  not verified native model consumption or provider billing.

## Validation

Run python -m atof.foundation for the read-only catalog and adapter inventory.
The command checks unique 48 catalog entries, engine/catalog consistency,
readiness coverage and unique adapter IDs. It does not call Copilot.
The expected readiness split is 7 text engines, 12 structured candidates,
7 controls and 22 runtime-required features; some have owned runtime previews.
All 48 remain registered; they are not all executable in native Copilot.

Run python -m pytest -q and python -m atof.review_runtime. The new regressions
check the shared finalizer for safe fallback, full-wire counts, retained
evidence representation and real-engine parity across MCP, native hook and
application preparation, including global OFF and metadata-only history.
Existing test contracts and package build paths are retained. The new branch
is included in the package workflow. No live paid model requests are made.

## Phase 1 release boundary

Passing automation establishes foundation readiness, not live Copilot
acceptance. The next phase is automatic runtime installation and discovery.
Separate later gates cover guided onboarding, supported native tool selection,
model-facing consumption, matched provider usage, and enterprise distribution.
Windows UI testing and full native host acceptance remain pending. Existing
MCP protocol subset and authorization limitations remain documented in the
universal setup guide.
