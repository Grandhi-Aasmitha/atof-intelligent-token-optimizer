# Phase 16 - Local Team Edition Installer

## Status

Implemented:
- per-user `%LOCALAPPDATA%\ATOF` storage paths for control, analytics and runtime state;
- safe migration of compatible legacy `%USERPROFILE%\.atof` runtime manifest and SQLite state;
- standalone Windows runtime entry and PyInstaller build specification;
- Inno Setup per-user installer with stop-before-upgrade, executable backup/rollback and explicit uninstall data choice;
- shared runtime discovery updates for VS Code and IntelliJ;
- GitHub Actions build, installed-runtime acceptance and cross-job artifact aggregation;
- version manifest, checksums, build metadata and a consolidated 14-criterion acceptance report.

The commit-level CI result is authoritative for installed-runtime acceptance. The
Windows job must pass the real installer lifecycle checks before the release
aggregation job can publish `ATOF-Team-Edition`. Missing IDE packages or any
required installed-runtime failure blocks the bundle.

## Local verification on 2026-12-09

- Baseline Python regression suite before this follow-up: 288 passed, 1 skipped.
- VS Code extension tests: 16 passed.
- PyInstaller 6.11.1 built `ATOF-Runtime.exe` successfully, including
  FastAPI/Starlette/Uvicorn modules and package metadata.
- Execution of the generated EXE was denied by the current Windows execution
  policy/environment (`Access is denied`). It was removed rather than committed
  or described as a successful runtime artifact.
- Inno Setup `ISCC.exe` was unavailable locally.
- Maven was unavailable locally, so IntelliJ compilation and installer acceptance
  require the GitHub Actions runners.

The follow-up commit adds regression tests for the WindowsPath failure, legacy
managed-root discovery, frozen Phase 13 verification, duplicate artifact
handling and release manifests. Its test results and subsequent workflow run
must be read from the commit/CI, not inferred from these baseline results.

This document does not claim live AI-agent interception or provider savings.

## Packaging architecture

The selected Team Edition architecture is a **PyInstaller standalone Windows
runtime** plus an **Inno Setup per-user installer**. This preserves the existing
Python engine and FastAPI/MCP application rather than introducing a duplicate
implementation. It avoids a system Python, virtual environment or package
download during normal installation.

The bundled executable is `ATOF-Runtime.exe`. Legacy source and wheel installs
remain compatible. Legacy runtime manifest migration preserves installation ID
and selected port. The manifest continues to store only the runtime schema,
installation ID, loopback port and auto-start policy. Runtime CLI invocations
are accepted only from the executable/interpreter under the managed root; no
environment-variable override bypasses this check.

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
- runs the Python regression suite and builds the standalone runtime;
- builds `ATOF-Windows-Setup.exe` and exercises actual install, upgrade,
  failed-upgrade rollback, runtime APIs, Phase 13 and uninstall on Windows;
- builds VS Code and IntelliJ 252/263 packages in independent jobs;
- downloads those job artifacts into one release job, validates package shape,
  and emits the complete SharePoint bundle with SHA256 and version metadata.

`Verification-Report.json` records PASS/FAIL/BLOCKED/NOT_TESTED evidence for
each acceptance criterion. Live AI-agent delivery and provider usage are
explicitly NOT_TESTED; they are not represented as optimization savings.

Signing status is `unsigned` unless approved organizational signing is
configured externally. An unsigned artifact must not be described as
enterprise-approved.

## Acceptance limitations

- The local machine denied execution of generated standalone binaries and lacks
  Inno Setup and Maven; only the Windows and IDE CI runners can close those
  acceptance gates.
- A GitHub Actions package build is not live Copilot/IntelliJ agent validation.
- Provider usage/cost remains unverified absent supported host receipts.
