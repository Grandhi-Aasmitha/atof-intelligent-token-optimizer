# Phase 22: Self-contained IDE distribution

## Architecture

The Windows packaging job builds one PyInstaller one-file `ATOF-Runtime.exe`. Its spec embeds the optimization engine, FastAPI/uvicorn dependencies, and Python runtime. The feature registry and dashboard resources are shipped as required sidecars because the frozen engine resolves them using package-relative filesystem paths. `runtime-manifest.json` contains SHA-256 and size entries for every executable/resource file, plus observed Authenticode result, signer subject when present, OS, architecture, and runtime version. The pipeline uploads this bundle once; VS Code and IntelliJ 252/263 consume that exact artifact. Maven remains the IntelliJ build system.

The packages carry the bundle at `runtime/windows-x64/` (VSIX) and `atof-intellij/runtime/windows-x64/` (plugin ZIP). Packaging validation checks the manifest schema and executable digest. Existing installed runtime discovery, per-user storage, lifecycle locking, health checks, and shared data continue to use the Phase 1–21 runtime implementation.

## Security and production status

The bundle is not an authorization mechanism. ATOF must not launch it unless the executable has a valid Authenticode signature from a publisher explicitly trusted by the organization and the release manifest has been obtained through the approved release channel. The build records observed signature status; an environment variable cannot mark a build approved. A valid signature alone is not proof that the organization approved its publisher.

No organization signing certificate, trusted publisher identity, or approved SharePoint manifest endpoint was provided for this implementation. Consequently, unsigned builds are development artifacts and generated release metadata marks production distribution `BLOCKED`. Do not install the package on developer machines as a way around SmartScreen, WDAC, AppLocker, or Defender. Ask IT to provide the approved signing identity and release-channel trust configuration before enabling automatic provisioning. The existing Windows installer remains available for approved administrative repair and backward compatibility.

The packages contain the runtime, but Phase 22 live automatic installation, publisher approval, upgrade/rollback, and clean-machine acceptance are not claimed as complete. The IDEs continue to reuse an already installed compatible runtime using the existing lifecycle. Installing an IDE package does not establish Copilot/Codex/Claude tool discovery, invocation, model consumption, or provider savings.

## Build and validation

CI runs Python regressions and the existing Windows runtime acceptance, builds the common executable once, and reuses the uploaded artifact for VSIX and both Maven plugin targets. Package validators reject a missing executable, missing manifest, or mismatched digest. The separate IntelliJ 263 workflow also builds and distributes a common runtime artifact for its own run.

After IT enables approved signing, release engineering must verify Authenticode status and publisher identity on the produced binary, issue the approved version manifest through the authenticated SharePoint library, and run the Phase 22 clean Windows scenarios: VS Code only, IntelliJ 252/263 only, both IDEs sharing one runtime, denied/tampered bundle, update/rollback, and uninstalling one IDE while the other remains connected. SharePoint upload remains manual until Graph or another approved authenticated connector is authorized.

## End-user installation

For an approved production release, download the compatible VSIX or IntelliJ ZIP from the organization's SharePoint release library and verify its published SHA-256 list. Install it using the IDE's normal extension/plugin UI. Follow the explicit ATOF provisioning approval prompt when that flow is enabled by the signed organization release. If the package reports a missing/unapproved publisher, stop and contact IT; do not change Windows security settings. Existing ATOF runtimes are shared per Windows user and should be reused by both IDE integrations.

VS Code requires the currently declared VS Code engine. IntelliJ uses the 252 package with JDK 21 or the 263 package with JDK 25. Existing host authorization and workspace trust prompts still apply. Use the ATOF Control Center/tool window for runtime health, global ON/OFF, verification, and the local dashboard.

## Updates, repair, and removal

Updates must come from an authenticated approved release manifest. Until an organization endpoint is configured, use the SharePoint browser for package download and install updates explicitly through the IDE. Never execute an update just because an IDE package or workspace asks. Preserve the shared runtime and analytics when removing one IDE integration; use the approved Windows installer for administrative repair. Production runtime upgrade and rollback support must not be advertised until clean-machine upgrade and failed-health rollback acceptance passes.

## Results and blockers

Automated package shape and digest validation can establish that IDE archives contain identical runtime bytes. It cannot establish signer trust, execution-policy approval, installation on clean machines, SharePoint access, live AI-agent behavior, or billed token savings. Those results remain blocked/not tested pending organization signing and authorized Windows/SharePoint acceptance infrastructure.
