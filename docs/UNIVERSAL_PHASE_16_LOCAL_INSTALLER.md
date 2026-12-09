# Phase 16 - Local Team Edition Installer

## Status

Implemented:
- per-user `%LOCALAPPDATA%\ATOF` storage paths for control, analytics and runtime state;
- safe copy-once migration of compatible legacy `%USERPROFILE%\.atof` SQLite state;
- standalone Windows runtime entry and PyInstaller build specification;
- Inno Setup per-user installer definition;
- shared runtime discovery updates for VS Code and IntelliJ;
- GitHub Actions build, lifecycle-test and release-bundle stages;
- actual-artifact release metadata and SHA256 generation.

Not yet proven until the Windows workflow executes:
- clean-machine installation without system Python;
- Inno Setup EXE creation;
- packaged runtime API/dashboard startup;
- upgrade and uninstall behavior;
- IDE launch against the standalone executable.

## Local verification on 2026-12-09

- Full Python regression suite: 288 passed, 1 skipped.
- VS Code extension tests: 16 passed.
- PyInstaller 6.11.1 built `packaging/windows/runtime/ATOF-Runtime.exe`
  successfully on Windows.
- Execution of the generated EXE was denied by the current Windows execution
  policy/environment (`Access is denied`). It was removed rather than committed
  or described as a successful runtime artifact.
- Inno Setup `ISCC.exe` was unavailable locally.
- Maven was unavailable locally, so the IntelliJ build was not executed.

This document does not claim live AI-agent interception or provider savings.

## Packaging architecture

The selected Team Edition architecture is a **PyInstaller standalone Windows
runtime** plus an **Inno Setup per-user installer**. This preserves the existing
Python engine and FastAPI/MCP application rather than introducing a duplicate
implementation. It avoids a system Python, virtual environment or package
download during normal installation.

The bundled executable is `ATOF-Runtime.exe`. Legacy source and wheel installs
remain compatible. The manifest continues to store only the runtime schema,
installation ID, loopback port and auto-start policy.

## Installation

Run `ATOF-Windows-Setup.exe` once as the standard Windows user. The installer
stores files below `{localappdata}\ATOF`, registers the shared runtime and
starts it automatically. Install the VS Code VSIX or matching IntelliJ ZIP.
The dashboard is available at `http://127.0.0.1:8080/dashboard`.

No system Python, pip, Node.js, Maven, Git, Docker or Azure setup is required
for daily use. Development-only tools remain in the maintainer workflow.

## Lifecycle

Both IDE integrations discover the installed runtime manifest and call the
single packaged executable. Concurrent requests reuse the existing process.
If the preferred port is occupied, the installer can select an approved nearby
loopback port. A foreign listener is never adopted or terminated.

`ATOF-Runtime.exe status`, `start`, `stop`, `ensure`, `register`,
`unregister` and `serve` preserve the existing lifecycle contract.

## Upgrade and uninstall

The installer is per-user and does not change system Python or PATH. The
upgrade flow retains existing analytics and control SQLite state and stops only
the owned runtime. Uninstallation asks through installer behavior whether to
preserve or remove user data; the script and release bundle must not
automatically delete IDE settings or AI-agent authentication.

Actual upgrade and uninstall acceptance remains pending a Windows runner or
clean Windows machine.

## CI

The `package-atof.yml` workflow:
- builds and verifies the standalone runtime;
- builds `ATOF-Windows-Setup.exe`;
- stages only real installer output;
- tests start/stop and loopback dashboard/API availability;
- generates SHA256, build metadata and a release bundle.

Signing status is `unsigned` unless approved organizational signing is
configured externally. An unsigned artifact must not be described as
enterprise-approved.

## Remaining blockers

- Execute the Windows GitHub Actions runner to produce and test a real installer.
- Run clean-machine installation and upgrade/uninstall acceptance.
- Verify VS Code and IntelliJ against the standalone executable.
- Execute live host integration only with explicit workspace and agent consent.
- Provider usage/cost remains unverified unless supported host receipts exist.
