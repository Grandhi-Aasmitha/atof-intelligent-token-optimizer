# ATOF Control Center for VS Code

Install the Windows Team Edition runtime and VSIX once. This extension requires a trusted local VS Code 1.105+ workspace. It discovers the managed runtime and port without system Python or manual backend startup. Use the Activity Bar Control Center for runtime status, shared ON/OFF policy, verification, reports, and diagnostics. See [the Phase 17 integration guide](../../docs/UNIVERSAL_PHASE_17_VSCODE_INTEGRATION.md) and [Team Edition quick start](../../docs/TEAM_EDITION_QUICK_START.md).

- Status bar: click ATOF ON/OFF to open the usage menu. The status reflects the shared local policy, not an authenticated AI connection.
- Command Palette: ATOF: Toggle Optimization changes the shared switch.
- Command Palette: ATOF: Ask AI with ATOF sends your task and optional selected text through local preparation first, then submits one user message via the approved VS Code Language Model API. It is a separate single-turn command, not interception of normal chat or automatic repository scanning. Response opens in an untitled editor.
- **ATOF: Connect Copilot** runs guided approval for the local runtime and authorized project files. Supported extension tools and MCP are tool-selection paths; Copilot may decide not to invoke them. Native hooks remain a separate opt-in path.
- **ATOF: Verify ATOF** runs packaged local Phase 13 checks. It does not use paid model calls. **ATOF: Disconnect Copilot Integration** removes only the selected exact ATOF-owned integration.

For build, use Node.js and an approved installed @vscode/vsce. In this directory run npm run check, npm test, npm run package. Install the generated VSIX using Extensions > Install from VSIX. No policy bypass or automatic dependency downloads.

## Prebuilt packages (recommended for installation)

Use [the prebuilt package guide](../../docs/INSTALL_PREBUILT_PACKAGES.md) and the repository's ATOF installable packages workflow. Download the artifact only after its job succeeds. Local Maven and VSCE are not necessary for installing the corresponding prebuilt plugin. The managed Windows runtime does not need system Python.

## Live owned Copilot token measurement (0.9.2)

Run **ATOF: Ask AI with ATOF** with authorized selected evidence. Select and approve a Copilot language model. The extension requests the selected model's token count for the original and prepared complete user messages before submitting exactly one prepared message. After a response, the notification shows both counts and their difference if the model supports countTokens. The dashboard retains local context estimates and an advisory response receipt. These counts exclude internal system/agent context and are not provider billing receipts. No extra generation is used for counting. Ordinary Copilot native chat remains tool-selected and is not intercepted.

## Guided plugin onboarding (0.10.0)
Prefer the [one-time setup guide](../../docs/UNIVERSAL_PLUGIN_SETUP.md) for the shared backend and credential-free local bridge. The manual HTTP setup above remains optional.

## Current native integration
See [Phase 4](../../docs/UNIVERSAL_PHASE_4_VSCODE.md). The compact usage popup summarizes retained Copilot candidates (including native hook records) and never implies provider savings. Enable Automatic Copilot Optimization is independent of MCP registration.
