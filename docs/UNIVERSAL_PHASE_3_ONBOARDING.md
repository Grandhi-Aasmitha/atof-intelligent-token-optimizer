# Phase 3 — Simplified onboarding (0.12.0)

Use the installed common managed runtime from Phase 2. No ATOF account,
login, PAT, API key, manually copied token, Python path or port is needed.
Copilot uses its existing sign-in and policy. Install the matching IDE plugin.

VS Code checks the installed Copilot/Copilot Chat extension and offers Connect
once in a trusted local project. It uses the documented Copilot Global
configuration location. IntelliJ checks for the installed Copilot plugin
and discovers existing personal MCP configuration files in known user
locations; exactly one valid candidate is suggested. Missing or ambiguous
locations retain a file-picker fallback via Copilot's native settings.
Plugin presence is not a login or entitlement check.

The user still selects explicitly approved project files and confirms the
personal configuration destination. The backend generates the credential,
stores it in the existing DPAPI/owner-private bridge store, and writes one
credential-free server definition. Existing unrelated entries remain intact.
No native approvals are bypassed. No hooks are installed automatically in
this phase: VS Code hook consent and live supported replacement are Phase 4.

Read-only discovery and inspection never authorize new files. An existing
registration is restored only when the exact generated entry, interpreter,
credential, port, project identity and registry grant match. A different
project, modified entry, revoked grant or conflicting ATOF server is not
silently replaced. The user must revoke/remove the old profile entry before
switching its scope. Global personal configurations may be invoked from
other sessions; the grant remains bound to the originally approved files.
No broad workspace crawling or token access.

After initial confirmation, reload/start the MCP server in normal Copilot
Agent mode and approve it if requested. The presence of a registration is
not proof of tool discovery, model consumption or token savings. Those
remain later acceptance gates. Eclipse/STS are unchanged in this phase.

Diagnostics: python -I -m atof.universal_onboard --ide vscode --workspace
<project> --discover; --inspect --config <personal path> --port 8080
(read-only). Existing explicit CLI registration and developer fallback remain.

Phase 2 follow-up: Windows smoke-test temporary directory is normalized to
its long resolved path; the original strict runtime link protections remain.
Windows package lifecycle must pass before declaring release readiness.

References: https://code.visualstudio.com/docs/agents/reference/mcp-configuration
https://docs.github.com/en/copilot/how-tos/copilot-in-your-ide/customize-copilot/extend-copilot-with-tools-and-context/extend-copilot-chat-with-mcp
https://microsoft.github.io/apm/guides/mcp-servers/
