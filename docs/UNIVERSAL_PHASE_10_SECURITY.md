# Universal Phase 10 – partial security hardening

Status: **partial implementation; not a release or enterprise security certification.** Follow-up extends sensitive-data checks to native hooks and owned cache admission, and adds explicit authorization for the new monitoring stream. See [Phase 1–10 audit](UNIVERSAL_PHASE_1_10_AUDIT.md).

Baseline: 04afed4029635941dc5cfb2a865c0d501c4be5c2. Phase 9 documentation reports an incomplete event stream,
explicit global-monitoring consent still pending, and one pre-existing regression failure.

## Changes

- Reuse the existing local hashed credential registry, explicit approved file list,
  filesystem identity checks, loopback/origin policy, control switch and fidelity gate.
- New registry grants expire after 30 days by default (local re-enrollment required).
  Existing grants without an expiry record remain valid until revoked and re-enrolled;
  this is a compatibility migration, not an expiry guarantee for legacy credentials.
- Reject likely sensitive task/file/output content, including common JWT, database URI
  and additional credential formats. No redaction is attempted for executable evidence.
- Reject narrow indirect-instruction patterns in retrieved content and returned text.
  Heuristic detection can miss attacks or reject benign material.
- Revalidate credential and grant before reads, optimization, and delivery. Revocation
  cannot recall bytes already delivered. Recheck existing global OFF policy.
- Common authenticated MCP admission: 120 admitted requests/minute per client,
  eight concurrent requests per process, 64 KB body limit, 10-second body read timeout,
  duplicate-key JSON rejection. No optimizer execution deadline or distributed rate limit.
- Fixed security decision metadata and generated correlation IDs in existing bounded
  registry activity. No new prompt, raw file or credential logging.

## Verification

From repository root, with Python 3.11+:

```powershell
python -m pip install -e ".[dev]"
python -m pytest -q tests/test_universal_phase10_security.py tests/test_universal_http.py
python -m pytest -q
```

New automated tests are supplied, not locally executed in the implementation environment.
CI must be checked independently. Existing IDE packages and authentication flow are unchanged.

## Remaining acceptance gates

- Secure all non-universal HTTP, legacy stdio and native/owned adapters with a common
  policy, without trusting arbitrary caller-supplied authorization claims.
- Explicit separate global monitoring consent and authenticated dashboard/event subscribers,
  real-time notification integration and cross-IDE packaging. Existing loopback status and
  analytics are not a multi-tenant authorization boundary.
- Enterprise TLS/authentication, configurable enterprise patterns and safe redaction,
  repository ignore rules, optimizer deadline/cancellation, and rigorous Windows race tests.
- RAG, memory and cache authorization/retention wherever actually implemented. Do not
  claim provider prompt/response cache support or invent a cache implementation.
- Dependency scans, complete security and regression tests, live IDE/Copilot acceptance.
- No model-consumption or provider-savings verification established by this change.

This scope assumes a trusted local OS account; it is not protection against malicious
processes running as that account. No Copilot credentials are collected.
