# v0.5.0 reference package review (2026-12-14)

Source: user-supplied ATOF-v0.5.0-Windows-x64-Development.zip. Static inspection only.
VSIX SHA-256 e5be09a916dba19da440f1405f417365f004001b8e592f259e4cf623c781fe86;
all 732 runtime file hashes match its included manifest. This is integrity
against the supplied manifest, not independent publisher authentication.

## Findings

- The reference embeds CPython 3.14.4, engine sources and dependencies.
  out/runtime.js and runtime_install.py implement hash-addressed runtime
  generations, verification, isolated import checks, locking, staged install,
  binding migration and recovery. No system Python or user-run install script.
- universal_cli.py and agent_universal.py use committed agent-specific activation.
  Copilot hooks and Claude hooks/MCP are configured separately; Codex starts
  and verifies its loopback gateway before changing its user-level provider.
  Reference ON is not proof of model consumption.
- The reference subscription_gateway.py routes to a private ChatGPT Codex
  backend and handles native authentication. Do not import this route or
  silently modify the user's provider/authentication. Use documented supported
  provider/CLI/ACP paths with explicit authorization.
- The reference OFF logic selects openai as provider, which may not restore
  an existing custom provider. Preserve our exact original configuration.
- telemetry_adapters.py separates host-exported model-call usage and coverage
  from estimates; apply the same distinction to our existing console reporting.
- The supplied development-verification.json reports 1600 Python tests passed,
  12 skipped, 17 control-center tests passed, and isolated VS Code 1.149.0
  install and upgrade in Ready/OFF state. Paid requests = 0, committed ON =
  false, VSIX unsigned. Matched native savings, right-side fusion replacement,
  enterprise input approval, signing and independent managed host/network-blocked
  initialization remain release gates. No IntelliJ artifact is supplied.

## First correction on existing verification branch

Existing MCP handoff issuance was restricted to Copilot even for valid
Codex/Claude candidates. Use authenticated grant surface and recorded
agent/surface when issuing receipts. Retain per-client challenge, expiry,
acknowledgement after stdout flush, OFF and no-provider-claims contracts.

## Next gates (not implemented here)

1. Evaluate separately approved embedded Python deployment for both IDEs,
   with an independently verified/pinned interpreter and wheel dependencies,
   versioned side-by-side payload, one shared runtime, locks, recovery,
   no adoption of another installation, preserve original data and approval.
   Never use embedded Python as fallback from a denied deployment.
2. Consolidate one-time explicit agent enablement with readback, distinguish
   runtime-ready/OFF, configured ON, observed adapter output, host consumption.
   Reuse current engine, hooks, MCP and existing control state, no dashboard.
3. Verify actual Copilot host replacement, then documented Codex and Claude
   direct dispatch/ACP paths. No generic prompt interception claim.
4. Match real host token usage and response quality ON/OFF, including cache
   counters and coverage. Require isolated clean Windows installs of both
   IDEs, network-blocked setup, upgrade/recovery, authorization before rollout.

Current team branch remains unchanged pending live acceptance.
