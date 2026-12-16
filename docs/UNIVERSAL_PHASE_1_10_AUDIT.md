# Universal Phase 1–10 audit and incremental corrections

Audit baseline: 2a8ce3801970a80ed7b59dd49eef69a610f0bf84. This is a follow-up, not an end-to-end release certification.
The universal phase numbering is authoritative here; older README phase labels refer
to earlier roadmaps.

## Observed baseline CI

GitHub Actions phase1-tests run 48009603184: 261 Python tests passed,
foundation inventory passed, 32 of 48 feature checks passed, 16 blocked, 0 failed;
7 automatic detection checks and 5 offline review checks passed.
Package workflow 48009603194 succeeded: Windows runtime lifecycle, VSIX,
IntelliJ Maven ZIP, Eclipse p2 and browser ZIP. This does not prove live Copilot use.

| Phase | Current scope / acceptance gap |
|---|---|
| 1 | Shared catalog and optimization pipeline; automated inventory passed. |
| 2 | Managed Windows runtime; automated package lifecycle passed; installed IDE UI not tested here. |
| 3 | Consent-based onboarding; live host enrollment pending. |
| 4 | Conditional VS Code hooks; actual host acceptance pending. |
| 5 | IntelliJ MCP retrieval; tool selection remains host-controlled; matching 263 profile needs separate build/acceptance evidence. |
| 6 | 32 locally checked, 16 blocked by runtime/integration requirements. Do not force unsupported features. |
| 7 | Dynamic eligibility and selection; automated detection passed. |
| 8 | Local emission acknowledgments; no independent model consumption evidence. |
| 9 | New separately authorized MCP stream, replay and opt-in dashboard refresh; native events, full IDE notifications and all-client synchronization still incomplete. |
| 10 | Expanded secret/injection handling and owned cache controls; legacy endpoint authorization, remote security and remaining controls still incomplete. |

## New changes

- Use separate explicit monitoring consent (one rotating 8-hour credential;
  stored as a digest). MCP workspace credentials cannot subscribe. The stream
  rechecks consent, provides retained registry events via SSE with sequence
  cursors, and emits only selected metadata. Dashboard token stays in memory;
  no URL, persistent browser storage or extra Copilot login. Existing polling
  continues for backwards compatibility. The existing loopback endpoints are
  still trusted-local-account APIs and are not secured by this new stream.
- Add a deduplicated MCP adapter-emission event; it means the adapter reported
  local output emission, not host consumption. Deduplication is bounded by
  existing 2,000-event retention. No history before the retained buffer.
- Extend sensitive and indirect-instruction checks to native hook replacement,
  and prevent known-sensitive input/output from entering the owned response
  cache. Disable explicit provider cache routing on sensitive input. Approved
  owned sender calls may still receive caller-authorized sensitive content;
  this is not an external DLP gateway. SDK owner must invalidate cache when
  permissions change. No claim of native Copilot response caching.
- Correct outdated IntelliJ Gradle guidance; Maven profiles remain unchanged.

## How to verify

From the existing Python environment:
```powershell
python -m pytest -q tests/test_universal_phase_audit.py
python -m pytest -q
python -m atof.foundation
python -m atof.verify_features
python -m atof.detection
python -m atof.review_runtime
python -m atof.universal_cli approve-monitoring --confirm
```
Open the local dashboard, enter the private credential in Live MCP activity,
then run an approved synthetic MCP request. Disconnect or revoke with:
```powershell
python -m atof.universal_cli revoke-monitoring
```
The new tests have not been locally executed by the audit author. Inspect CI
for this commit before using the packages.

## Remaining

Complete authenticated legacy APIs/stdio/native adapters, Windows adversarial
file-access tests, dependency vulnerability scanning, enterprise TLS and
identity, configurable exclusions and retention, full event coverage, and
live supported IDE acceptance. The 16 blocked feature checks cannot become
real native capabilities without appropriate supported host/provider
interfaces. No private interception or fake provider-savings evidence.
