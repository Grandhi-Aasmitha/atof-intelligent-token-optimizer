# ON/OFF validation and runtime diagnostics

Installed IDE extensions do not establish a running service. ON means the
local effective policy is enabled and the IDE checked the local runtime;
it does not assert a native agent used a tool or consumed a prepared prompt.
OFF is a healthy runtime with local transformations disabled. BLOCKED means
the enterprise gate denies optimization or its lease is unavailable.
UNAVAILABLE means setup, trust, health, identity or settings could not be
validated. Do not delete runtime registration or change machine policy.

VS Code: open ATOF Validation output and run ATOF: Toggle Optimization.
IntelliJ: ATOF tool window, Turn ON / Turn OFF. The existing shared service
persists the setting; each IDE reads back the effective state. Use only an
authorized installation. A legacy development service, if already authorized,
can be checked in VS Code via configured loopback URL; IntelliJ requires a
managed installation. No approval checks were removed.

Check port/identity through ATOF diagnostics. On Windows, read-only diagnostics:
  Test-Path "$env:LOCALAPPDATA\ATOF\runtime\runtime.json"
  Test-Path "$env:LOCALAPPDATA\ATOF\runtime\ATOF-Runtime.exe"
  Test-Path "$env:LOCALAPPDATA\ATOF\runtime\venv\Scripts\python.exe"
  Test-Path "$env:USERPROFILE\.atof\runtime\venv\Scripts\python.exe"

If managed runtime exists, read its manifest and query its registered port:
  $m = Get-Content "$env:LOCALAPPDATA\ATOF\runtime\runtime.json" | ConvertFrom-Json
  $base = "http://127.0.0.1:$($m.port)"
  Invoke-RestMethod "$base/v1/runtime/status"
  Invoke-RestMethod "$base/health"
  Invoke-RestMethod "$base/v1/control" | ConvertTo-Json -Depth 6

Compare manifest ID/port and service ID/port; local_enabled is the persisted
preference on updated engines, settings.enabled is effective policy.
Old compatible engines may omit local_enabled. If policy reports BLOCKED,
contact the administrator. Missing runtime requires authorized provisioning.
Do not manually force the UI to ON.

Use ATOF: Validate Copilot Dispatch (Synthetic) in VS Code with a signed-in
approved Copilot model. Repeat ON and OFF with the same model. A reducing
candidate may be sent only when the immediate pre-dispatch policy read allows
it; if OFF/unavailable, send the original. The last read is a point-in-time
check, not an atomic lock over external provider calls. Verify model response
and retry limit=3, original vs selected message counts and the dispatch
evidence. No provider billing claims are made by console counts.

Native Codex/Claude/Copilot MCP events report candidate context estimates and
actual candidate feature IDs. They do not establish original prompt dispatch,
actual token counts or policy at historical dispatch; those fields remain
unknown. Live verification and matched host usage remain separate gates.
