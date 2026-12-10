# Phase 17 – VS Code Team Edition integration

## Architecture

The VS Code extension is the user interface and supported Copilot integration layer. It reuses the Phase 16 per-user Windows runtime under %LOCALAPPDATA%/ATOF/runtime/, the existing 48-feature planner and optimizer, shared control API, fidelity checks, analytics, and dashboard. The extension reads the validated runtime manifest, checks the runtime identity and release version, and uses the manifest port. It does not start system Python or create another optimizer.

The ATOF Activity Bar Control Center displays extension and runtime version, connection and Copilot integration evidence, the effective shared ON/OFF policy, latest context estimates, executed feature IDs, activity time, fidelity, and delivery status. The dashboard remains the existing runtime dashboard.

The extension contributes a VS Code Language Model Tool and supports the VS Code MCP server definition API. These are supported Copilot tool paths. Copilot chooses whether to invoke a tool; MCP registration or an adapter acknowledgement is not proof of automatic selection, host acceptance, model consumption, or billing. Native hooks are optional and require explicit project approval.

The packaged Windows executable exposes onboard, mcp, and hook subcommands so an installed VSIX can reuse the frozen Phase 16 runtime for configuration and host integration without system Python. Existing virtual-environment installs retain their Python module commands.

## Installation prerequisites

- Windows x64 and a trusted local VS Code workspace.
- GitHub Copilot installed and authenticated normally by the user.
- A matching ATOF Team Edition runtime installer and VSIX. The current VS Code engine declaration is ^1.105.0; package verification checks this declared minimum.
- Organization approval for the explicitly selected project files and any Copilot integration.

Azure, Azure DevOps, cloud mode, Python, and external AI credentials are not required for normal local operation. Cloud mode remains opt-in.

## Install and connect

1. Install ATOF-Windows-Setup.exe once for the Windows account.
2. In VS Code, use Extensions → Install from VSIX and select ATOF-VSCode.vsix.
3. Open one trusted local workspace and choose the ATOF Activity Bar icon.
4. Select Connect Copilot. ATOF checks the runtime, Copilot extension, trust state, and existing registration. Review the files and permission explanation, then explicitly approve.
5. Start a new Copilot Chat or Agent session. Check the available tools. The Control Center reports registration and observed discovery separately.

Setup is idempotent when the existing registration still matches the selected workspace and runtime. It does not overwrite unknown or modified configuration. Copilot authentication and model selection remain with VS Code.

## Daily use and ON/OFF behavior

Use normal Copilot Chat. The model may select the contributed ATOF tool when relevant; a tool may prepare an optimized candidate from files the user explicitly approved. Existing native hook behavior only applies when those hooks are separately approved and supported by the selected Copilot host.

The Control Center reads the shared runtime policy. ON makes supported paths eligible. OFF prevents optimization transformations and leaves ordinary Copilot available. The extension never creates an independent UI-only policy.

Use View Dashboard for the existing local analytics and reports. Local estimated context tokens, estimated reductions, delivery stage, fidelity and feature outcomes are distinct from model input or provider billing. Missing usage stays unavailable.

The atof.notificationsEnabled setting controls fresh eligible optimization notifications. Startup polling seeds historical event IDs without replaying them. Notifications link to the existing dashboard and label estimates and unverified model use.

## Verify ATOF

Select Verify ATOF in the Control Center or run ATOF: Verify ATOF from the Command Palette. It calls the installed runtime's one-click verification route, which executes Phase 13 local feature, detection, fidelity, ON/OFF comparison and controlled delivery checks in isolated temporary analytics. It makes no paid provider calls.

The extension displays PASS_LOCAL or BLOCKED and the feature/detection counts. Detailed local status is under ATOF: View Diagnostics in the Output panel. Level 3 model consumption and Level 4 provider usage remain NOT_VERIFIED_LIVE / NOT_VERIFIED_PROVIDER unless independent evidence is available.

## Troubleshooting

| Control Center status | Action |
| --- | --- |
| Runtime not installed | Install or repair ATOF-Windows-Setup.exe. |
| Runtime suspended | Select ATOF: Start or Resume Runtime only when you intend to resume it. |
| Runtime identity/version mismatch | Install the compatible Team Edition runtime. Do not kill another process on the port. |
| Workspace untrusted or remote | Use a trusted local workspace. ATOF does not collect remote or untrusted workspace evidence. |
| Copilot extension unavailable | Install/sign in to Copilot through VS Code and retry. |
| Registration conflict | Keep the existing configuration unchanged; inspect the ATOF entry and resolve it manually or disconnect an exact ATOF-owned entry. |
| No tool discovery observed | Start a new Copilot session and check its enabled tools. Registration alone is not discovery. |
| No optimization candidate | Confirm the shared switch is ON and that the request has eligible, explicitly approved evidence. ATOF can safely return no candidate. |
| Verification blocked | Open Diagnostics, repair the local runtime, and retry. Verification never falls back to system Python. |

ATOF failures fail open for Copilot's normal functionality. The separate Ask AI with ATOF command does not silently submit original evidence if preparation fails; it asks before sending the original.

## Upgrade and removal

Install the newer runtime package and VSIX from the same Team Edition workflow run. Keep the runtime and extension release line matched. The shared runtime installer preserves its user policy and analytics on upgrade.

Use ATOF: Disconnect Copilot Integration to remove an exact personal MCP entry, exact workspace hooks, or the extension-provided MCP contribution. Unknown or modified entries are not overwritten or deleted. Removing an extension does not automatically remove the shared runtime or retained user data; use the Windows uninstaller for runtime removal.

## Tests and release evidence

CI runs the full Python regression suite, VS Code syntax checks and mocked unit tests, feature verification, Phase 13 verification, Windows frozen-runtime lifecycle acceptance, VSIX shape validation, and dependency/secret scans. The Windows job smoke-tests frozen runtime commands. CI artifact success is not live extension-host or authenticated Copilot acceptance.

Local validation for this implementation: **306 Python tests passed, 1 skipped**; **24 VS Code extension tests passed**; JavaScript syntax checks passed. Focused runtime/onboarding/release tests passed **34/34**. Packaged Phase 13 verification returned **PASS_LOCAL**, covered all 48 features (32 local checks passed; remaining runtime-dependent items are not marked as live passes), passed dynamic detection **7/7**, made zero paid calls, and kept Levels 3 and 4 unverified. The Windows frozen-executable hook/onboarding smoke checks and final VSIX package validation run in GitHub Actions after push.

Release metadata is aligned at **0.18.0** for the Python runtime, Windows installer, VS Code extension, and IntelliJ plugin. The local VSIX built successfully at 34.16 KB; its SHA-256 is CC526437B970C440A2C519967D87C547EC6A6C9501F05EEA043696A29265F04B. VSCE warned that the private extension has no LICENSE file; package shape/version validation passed. CI builds and publishes the complete Team Edition installer and IDE package bundle.

The Phase 16 baseline commit 2e21a77bcaabf2f3771f4131210ce3489055eacc has a successful Windows installer acceptance report with overall status PASS and successful package, VSIX, full Python regression, and security workflow runs. These are baseline evidence, not Phase 17 live Copilot acceptance.

Live acceptance remains a separate approved-machine task. Use the nine scenarios below and record evidence without prompts, source content, credentials, or other sensitive values.

## Live acceptance runbook

1. **Fresh install:** install the Windows runtime and VSIX. Confirm runtime identity, compatible version, selected manifest port, health, and Control Center values.
2. **One-time onboarding:** approve a synthetic project file and connect. Restart VS Code and confirm unchanged setup is recognized without rewriting configuration.
3. **Normal Copilot request:** submit a normal request involving a synthetic repeated error log. Confirm the host invokes an available ATOF tool or hook, dynamic feature selection, fidelity, request ID, and a fresh report. Record candidate and delivery evidence separately.
4. **OFF-mode:** turn the shared switch OFF and repeat equivalent synthetic work in a new conversation. Confirm no ATOF transformation and normal Copilot operation.
5. **Notifications:** trigger one new eligible report. Confirm a single correctly attributed notification and its dashboard action; confirm historical records are not replayed.
6. **One-click verification:** run Verify ATOF from the Control Center. Confirm packaged local checks pass without a paid model call.
7. **Runtime recovery:** terminate only the disposable owned test runtime. Confirm bounded recovery; do not disturb unrelated processes using a port.
8. **Upgrade:** install a compatible newer VSIX/runtime pair and confirm shared policy, analytics and approved registration remain intact.
9. **Safe removal:** remove the ATOF MCP entry or hook. Confirm unrelated configuration remains and normal Copilot continues.

Unless separately measured, report Level 1 estimates only. Level 3 model consumption and Level 4 matched provider/billing usage require independent evidence and remain pending.

## Known limitations

- Copilot can choose not to invoke a contributed tool. Automatic selection for each normal prompt is not guaranteed.
- A returned candidate or host hook output is not evidence that Copilot consumed it.
- Provider usage/billing receipts are not inferred from estimates, adapter acknowledgements, or synthetic verification.
- This repository has no live authenticated VS Code/Copilot test credential or approved developer machine; those acceptance scenarios must be executed by the team.
