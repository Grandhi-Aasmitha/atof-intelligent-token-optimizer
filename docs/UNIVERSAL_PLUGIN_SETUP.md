# ATOF 0.10.0: one-time Copilot onboarding

Install the shared engine once and start the universal backend (port 8080 by default in the new plugins):
    .\scripts\Install-ATOFUniversal.ps1 -Verify
    .\scripts\Start-ATOFUniversal.ps1 -Port 8080

Install the updated ATOF VSIX or IntelliJ plugin ZIP in the corresponding IDE. Keep the normal GitHub Copilot plugin and sign-in. Existing IDE plugins are UI helpers, not separate optimizers. IntelliJ remains Maven-built for IDEA 2025.2 (252.*), Java 21.

## VS Code
Open a single trusted local project. Command Palette → ATOF: Connect Copilot (One-Time Setup). Enter the backend port, select the installed ATOF Python executable (usually .venv\Scripts\python.exe in the ATOF checkout), select approved project files, review the personal Copilot Global file and confirm. The wizard creates one registry grant and a credential-free stdio MCP entry. It does not edit workspace files. Start a new **Copilot harness** Agent session, open Chat: Open Customizations → MCP Servers and approve/start atof-universal. Use ATOF: Universal Connection Diagnostics and ATOF: Open Universal Center.

## IntelliJ
Open the ATOF tool window → Connect Copilot (One-Time Setup). Enter the same port, select the same Python installation. In Copilot Chat, Agent mode → Configure MCP server → Add MCP Tools, locate the personal mcp.json; save and close its editor, then select that existing file in the wizard. Select approved files and confirm. Reload the Copilot server/session and approve atof-universal. The tool window displays registration/discovery state. Both clients use the same backend and dashboard.

## Architecture
Native Copilot stdio client → local universal_bridge process → authenticated loopback HTTP /mcp → same optimizer. No token copied into the IDE configuration, no GitHub token read, no environment-variable setup. Windows current-user DPAPI protects the local bridge credential; POSIX uses owner-only files. The registry keeps only the token hash. No token in command arguments, plugin output or logs. This is local OS-account trust, not enterprise SSO. No remote or sandbox escape; host policy still applies.

One registration per personal Copilot profile for an explicitly approved project. It is not an assertion of the active IDE workspace: another session using that profile can call the same approved grant. Disable the MCP server when switching projects; revoke and remove the prior entry before creating a new grant. Existing ATOF entries in the selected file are refused, not overwritten. Remove old optional ATOF MCP definitions through their own settings if they conflict. Do not modify unrelated config. JSONC/invalid/duplicate-key configs and linked files are refused. Close the configuration editor before setup. If IntelliJ mcp.json does not exist, create it through Copilot's own setup. For other VS Code config formats use the existing documented manual method.

If setup succeeds but discovery is absent, use the host's MCP UI and check organization permission. If discovery succeeds but the tool is not called, first test explicit invocation then normal Copilot questions; MCP cannot force every prompt through ATOF. For eligible reductions verify candidate_returned and before/after estimates at /universal, and model-facing consumption separately. Actual provider savings remain unverified until matched complete usage comparisons.

Revoke a grant with the existing CLI:
    python -m atof.universal_cli status
    python -m atof.universal_cli revoke --id CLIENT_ID
Then remove only the atof-universal entry in the personal Copilot MCP settings. The old local credential is ineffective after revocation. Neither wizard creates/starts the engine automatically; install and start once first. Optional existing logon task may start the service. Actual IDE acceptance and Windows setup need validation.

Documentation: https://code.visualstudio.com/docs/agents/reference/mcp-configuration and https://docs.github.com/en/copilot/how-tos/copilot-in-your-ide/customize-copilot/extend-copilot-with-tools-and-context/extend-copilot-chat-with-mcp?tool=jetbrains

## Simplified dashboard (universal-simple-v14)
Open `/dashboard` on the selected local port. `/universal` now redirects to the Connections section of the same page. The top-level view contains the shared ON/OFF policy, two Copilot IDE registrations and recent discovery status, latest request estimates and features, and recent Copilot activity. Expand Request history or Advanced for the original detailed reports, feature catalog, recorded usage and verification. Missing records remain empty, not zero savings. Discovery is historical; model consumption and actual savings are not inferred. The IntelliJ panel uses a single toggle, connection setup, refresh and one dashboard link. No optimization logic or authorization policy changed.

## Compact status-bar usage (0.10.1)
In VS Code hover over ATOF ON/OFF for the compact native summary, or click for the usage/action menu. IntelliJ has a bottom status widget; click for the small anchored usage popup. Both query `/v1/universal/usage` from the same local service, showing estimated reductions from accepted universal MCP candidates across both clients in the last five hours and seven days, and latest before/after and percentage. Only retained events (maximum 2,000) are included; missing candidate data is unavailable, not zero. No provider plan limits, credits or actual savings are asserted. Manage usage opens the existing dashboard; setup and ON/OFF remain available. VS Code uses its documented Markdown hover and native Quick Pick APIs rather than private Copilot popup APIs. IntelliJ uses a standard custom status-bar widget and native Swing popup. Live UI verification remains required.

## Current consolidation branch
Use the managed installation and Phase 3/4 guides instead of legacy manual Python path selection. See [Phase 3](UNIVERSAL_PHASE_3_ONBOARDING.md), [Phase 4](UNIVERSAL_PHASE_4_VSCODE.md) and [merge notes](FOUNDATION_BRANCH_MERGE.md).
