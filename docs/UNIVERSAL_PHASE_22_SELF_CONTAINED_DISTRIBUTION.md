# Phase 22: Self-contained IDE distribution

## Architecture

The Windows packaging job builds one PyInstaller one-file `ATOF-Runtime.exe`. Its spec embeds the optimization engine, FastAPI/uvicorn dependencies, and Python runtime. The feature registry and dashboard resources are shipped as required sidecars because the frozen engine resolves them using package-relative filesystem paths. `runtime-manifest.json` contains SHA-256 and size entries for every executable/resource file, plus observed Authenticode result, signer subject when present, OS, architecture, and runtime version. The pipeline uploads this bundle once; VS Code and IntelliJ 252/263 consume that exact artifact. Maven remains the IntelliJ build system.

The packages carry the bundle at `runtime/windows-x64/` (VSIX) and `atof-intellij/runtime/windows-x64/` (plugin ZIP). Both IDEs validate platform, compatible version, exact bundle file set and SHA-256 values, then ask Windows to verify Authenticode status and the machine-policy publisher thumbprint before launching the bundled provision command. The frozen runtime independently repeats bundle and machine trust checks. Provisioning uses a per-user cross-process lock, stages and replaces files in `%LOCALAPPDATA%\ATOF\runtime`, reuses `runtime.json` identity and port, then starts and verifies API identity, version and health. A compatible update requires explicit user approval and restores prior files/configuration if startup or health verification fails.

## Security and production status

The bundle is not an authorization mechanism. ATOF must not launch it unless the executable has a valid Authenticode signature from a publisher explicitly trusted by the organization and the release manifest has been obtained through the approved release channel. The build records observed signature status; an environment variable cannot mark a build approved. A valid signature alone is not proof that the organization approved its publisher.

No organization signing certificate or trusted publisher identity was provided. Consequently, unsigned builds are development artifacts and generated release metadata marks production distribution `BLOCKED`. The runtime build can emit `APPROVED` only when Authenticode reports `Valid` and `ATOF_APPROVED_RUNTIME_PUBLISHER_THUMBPRINT` matches the observed signer; at install time that thumbprint must also match `HKLM\Software\Policies\ATOF\ApprovedRuntimePublisherThumbprints`. Controlled test fixtures exercise provisioning logic without authorizing production execution. Do not install the package on developer machines as a way around SmartScreen, WDAC, AppLocker, or Defender. Ask IT to provide the approved signing identity and machine policy.

Automatic provisioning and rollback logic are implemented and covered by controlled automated tests. Publisher approval is not configured and clean-machine IDE-only acceptance has not been run; production execution therefore remains blocked and this phase is not yet accepted. Installing an IDE package does not establish Copilot/Codex/Claude tool discovery, invocation, model consumption, or provider savings.

## Build and validation

CI runs Python regressions and the existing Windows runtime acceptance, builds the common executable once, and reuses the uploaded artifact for VSIX and both Maven plugin targets. Package validators reject a missing executable, missing manifest, or mismatched digest. The separate IntelliJ 263 workflow also builds and distributes a common runtime artifact for its own run.

After IT enables approved signing and machine policy, release engineering must run the clean Windows scenarios: VS Code only, IntelliJ 252/263 only, both IDEs sharing one runtime, denied/tampered bundle, update/rollback, and uninstalling one IDE while the other remains connected. SharePoint upload remains manual until Graph or another approved authenticated connector is authorized.

## End-user installation

For an approved production release, download the compatible VSIX or IntelliJ ZIP from the organization's release library and verify its published SHA-256 list. Install it using the IDE's normal UI and explicitly approve runtime provisioning. If the package reports a missing/unapproved publisher, stop and contact IT; do not change Windows security settings. Existing ATOF runtimes are shared per Windows user and reused by both IDE integrations.

VS Code requires the currently declared VS Code engine. IntelliJ uses the 252 package with JDK 21 or the 263 package with JDK 25. Existing host authorization and workspace trust prompts still apply. Use the ATOF Control Center/tool window for runtime health, global ON/OFF, verification, and the local dashboard.

## Updates, repair, and removal

Runtime update checks compare the installed distribution version with the IDE-bundled runtime. Users explicitly approve updates; downgrades are refused, current identity/port and shared data are preserved, and failed health checks restore the previous runtime. A production update remains blocked until publisher policy and clean-machine acceptance pass.

## Results and blockers

Automated unit fixtures validate checksum rejection, platform/publisher rejection, shared identity preservation and rollback. They cannot establish actual signer trust, execution-policy approval, VSIX-only or IntelliJ-ZIP-only installation on clean machines, SharePoint access, live AI-agent behavior, or billed token savings. Signing approval and clean-machine installation acceptance remain BLOCKED/NOT TESTED pending organization signing and authorized Windows acceptance infrastructure.
