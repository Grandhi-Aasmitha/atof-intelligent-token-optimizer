# Phase 9 progress and verification

**Status: incomplete.** This is not a Phase 9 release. Follow-up: a separate-consent MCP activity stream and opt-in dashboard refresh have been added; see [the Phase 1–10 audit](UNIVERSAL_PHASE_1_10_AUDIT.md). The historical findings below describe the prior implementation.

## Implemented

The existing analytics summary now counts skipped and failed recent requests,
groups requests by assistant and, where supported by native hook records, IDE,
and identifies missing IDE attribution as unknown. The dashboard displays
these counts and existing candidate and feature estimates. It continues to
poll every five seconds; it does not use a real-time stream. The summary is
limited to the latest 200 records and includes test requests.

Candidate generation does not establish context delivery, model consumption,
or provider savings. The existing Phase 8 handoff receipt only reports local
adapter output emission. Analytics remain opt-in metadata-only storage.

## Pending

- Implement explicit cross-workspace monitoring consent and subscriber
  authorization, and a centralized event stream with replay, deduplication
  and reconnection. Existing workspace-specific MCP grants must not silently
  become global monitoring grants.
- Publish correlated started, applied, skipped, failed and acknowledged
  events without leaking content or secrets.
- Update VS Code, IntelliJ, Eclipse and STS controls and notifications,
  configuration, tests and supported packages. IDE identity is not currently
  reliably recorded for every integration.
- Add event-driven dashboard refresh, complete request and feature/IDE/agent
  analytics, and separate optimization and AI response latency.
- Verify global switch synchronization, real-time delivery and reconnect,
  multiple clients, Phase 8 acknowledgments and negative authorization cases.

The user selected separate explicit consent for global monitoring; it is not
implemented in this progress update. No live Copilot acceptance or
provider-verified savings have been established.

## Local commands

From the repository root on Windows:

```powershell
py -3.11 scripts\start_atof.py --port 8080
.\.venv\Scripts\python.exe -m pytest -q
Set-Location ide\vscode
npm run check
npm test
```

Open `http://127.0.0.1:8080/dashboard` and keep the launcher running. The
dashboard and automated tests do not establish live IDE acceptance.

## Verification in this working tree

- The full Python regression run had 250 passes, one skip and one failure:
  `test_register_conflict_and_stable_port`
  received `http.client.BadStatusLine` while probing an alternate local port.
  The same test failed before the Phase 9 changes and again in isolation.
- The focused analytics, dashboard and Phase 8 delivery regression run passed
  33 tests.
- VS Code syntax checks and 15 extension tests passed. These are automated
  tests, not evidence of live Copilot operation.
