# ATOF Team Edition quick start

## Install once

1. Download the approved **ATOF-VSCode.vsix** or compatible IntelliJ ZIP and verify its SHA-256 against the approved release manifest.
2. Install the IDE package using the IDE's normal Extensions/Plugins UI. Packages carry the shared Windows runtime; system Python and a separate setup executable are not required.
3. On first start, approve provisioning when prompted. ATOF verifies every bundled SHA-256, Windows x64 compatibility, Authenticode status, and the publisher thumbprint in your organization's machine policy before it starts the bundled provisioner. The runtime is installed under `%LOCALAPPDATA%\ATOF\runtime`; both IDEs reuse that installation. The Control Center/tool window reports actual health and port.
4. Select **Connect Copilot**. Review the requested project files and approve the local Copilot integration. ATOF does not ask for Copilot credentials.

**Security status:** Provisioning is fail-closed. Production builds stay blocked until IT signs the runtime and configures the approved publisher thumbprint in `HKLM\Software\Policies\ATOF\ApprovedRuntimePublisherThumbprints`. Unsigned development builds cannot provision. Contact IT if approval is missing; do not disable SmartScreen, Defender, WDAC, or AppLocker. See [Phase 22 distribution](UNIVERSAL_PHASE_22_SELF_CONTAINED_DISTRIBUTION.md).
5. Confirm the supported tool appears in Copilot Chat. Tool availability does not guarantee that Copilot will select it for every request.

For IntelliJ IDEA, install **ATOF-IntelliJ-252.zip** on 252.* or **ATOF-IntelliJ-263.zip** on 263.* using **Settings > Plugins > gear > Install Plugin from Disk**. Restart if requested, then open **View > Tool Windows > ATOF** and use the same **Connect Copilot** and shared ON/OFF controls. Use the ZIP matching your IDE build. See [Phase 18 IntelliJ integration](UNIVERSAL_PHASE_18_INTELLIJ_INTEGRATION.md).

To add local Codex CLI/IDE or Claude Code CLI/IDE support, use **Connect Codex** or **Connect Claude Code** in the same ATOF Control Center/tool window. Select the specific host surface and explicitly approve project files. This uses the packaged runtime and the agent's documented MCP CLI; your existing agent sign-in remains with that agent. The Control Center reports registration and observed tool discovery separately. Host discovery, tool invocation, model consumption, and provider usage require separate evidence. See [Phase 19 multi-agent integration](UNIVERSAL_PHASE_19_MULTI_AGENT_INTEGRATION.md).

## Optional separately approved Python deployment

If your organization independently permits the Python deployment, install the IDE package and select **ATOF: Set Up Approved Python Runtime** (IntelliJ: **Set Up Approved Python Runtime**). An approved existing CPython 3.11 x64 installation is required. ATOF configures its managed venv from an offline wheel bundle. No fallback from a denied executable occurs. See [approved Python runtime](APPROVED_PYTHON_RUNTIME.md).

## Daily use

- Open Copilot Chat and work normally. For supported source retrieval, Copilot can call the ATOF extension tool; approved MCP and native hook paths are also available where configured.
- Use the Control Center to view the effective shared **ON/OFF** policy. OFF disables ATOF transformations and does not disable normal Copilot.
- Select **Verify ATOF** to run the packaged, offline Phase 13 checks. No paid model call is made.
- Select **View Dashboard** for the unified local dashboard. Overview defaults to agent activity and supports date, agent, and provenance filters; diagnostics and owned-app activity remain selectable. Use Feature Analytics for observed execution counts, History for recent events, and Verification Center for offline checks. Token reductions are estimates; they are not provider billed savings. Optional cross-workspace monitoring credentials are not required for local activity.
- Use **Team Reporting** only when your organization wants team aggregates. It is disabled until you opt in. Generate and review the metadata-only JSON or CSV ZIP, then upload it manually using your normal SharePoint access. Automatic SharePoint upload is blocked without approved Microsoft Graph authorization. The release `Team-Reporting` folder includes the schema, sample, import instructions, and Excel dashboard. See [Phase 21 SharePoint reporting](UNIVERSAL_PHASE_21_SHAREPOINT_REPORTING.md).
- ATOF starts the installed runtime only when its manifest permits autostart. A runtime you explicitly suspended stays stopped until you choose **Start or Resume Runtime**.

The runtime chooses its port during installation. The IDE discovers that port; do not enter a URL or start a Python process. Use **ATOF: Check for Runtime Updates** in VS Code or **Check for Runtime Updates** in IntelliJ to review and approve a compatible runtime update. A failed health check restores the previous runtime. Missing publisher approval, invalid checksums, or incompatible packages produce an actionable block message; contact IT to resolve trust configuration.

If the runtime registration remains but its executable is missing, ATOF reports an incomplete installation and offers **Repair Runtime** (VS Code) or **Start or Resume Runtime** (IntelliJ). Repair verifies the bundled publisher and checksums again, then preserves the registered runtime identity and existing user data. Permission errors and unsafe paths stop repair with separate diagnostics.

To disconnect, use **ATOF: Disconnect Copilot Integration** and select the integration to remove. ATOF removes only its exact entry or hook and preserves unrelated Copilot configuration. Uninstalling the extension does not uninstall the shared runtime or erase reports.
