# Phase 5 — IntelliJ normal Copilot retrieval (0.14.0)

## Install

Upgrade the managed Windows runtime using the 0.14.0 ATOF-Core-Windows bundle.
Install the plugin matching your IntelliJ build: ATOF-IntelliJ for 252.* (JDK
21 build) or ATOF-IntelliJ-263 for 263.* (JDK 25 build). Both are built using
Maven. No local Maven/Gradle is required to install prebuilt ZIPs. VS Code
0.14.0 continues using the same runtime and Phase 4 hooks. No separate
backend or login; existing Copilot sign-in and host permissions remain.

## One-time configuration

Open a trusted local project and ATOF tool window. Click Connect Copilot;
approve explicit files. The managed runtime discovers personal MCP settings
when unambiguous; use the host's Add MCP Tools file-picker fallback otherwise.
The selected personal config location is remembered per project and inspected
on recovery. A grant and token-free stdio bridge definition are created
without changing other MCP entries. Reload Copilot Agent mode and approve
atof-universal. Do not use the global server in unrelated project sessions.

After registration, approve the optional Enable automatic retrieval dialog
(or use that button later). It appends one generic ATOF instruction block
to .github/copilot-instructions.md. Existing bytes (including BOM and
line endings) are preserved, no file paths/credentials are included, and
a modified block or linked path is refused. The explicit Remove retrieval
guidance action restores the previous bytes when the block remains an exact
suffix. A newly created file is left empty after removal. Close any editor
of the instruction file before writing. Review source-control changes and
team policy; this repo-wide instruction can affect other Copilot clients.
It is not a permission grant or forced tool routing. If you need to remove
it after changing the file, review and edit manually.

GitHub documents JetBrains support for MCP and repository-wide instructions,
not native Copilot command hooks. Thus normal read-only tasks can prefer
atof_read_context, but automatic tool choice is controlled by Copilot.
Unsupported and OFF paths use the existing fallback. No new custom chatbot,
private APIs, proxy, model call, or automatic rewrite of every prompt.

## Live verification

Create a new synthetic app.log (150 identical heartbeat ok lines and a final
RuntimeError: database unavailable), and approve it in Connect Copilot.
Start a new normal Agent session. Ask: "Analyze the error in app.log and
recommend a solution. Do not modify files." No ATOF mention. Inspect the
Copilot tool call and ATOF panel. For troubleshooting explicitly request
atof_read_context with kind error_output and exact project-relative path.

The new loopback metadata endpoint GET /v1/universal/clients/{client_id}/activity
reports only retained events for one registered client: initialize, tools/list,
last retrieval outcome and previous positive candidate, estimated token counts,
feature IDs and skips. The IntelliJ panel and usage popup distinguish
registration, discovery, original retained, skip and candidate returned.
The global five-hour/seven-day popup remains all-client MCP estimates.
Metadata is not a live connection indicator; old events may remain until
the 2,000-event global retention limit. No model consumption or billed savings
is inferred. Compare OFF/ON and response quality in later live acceptance.

Tests exercise authorized config/consent and byte preservation, changed block
rejection, revoked grants, simulated MCP calls with client-scoped metrics,
and Java display projection. Live JetBrains/Copilot behavior still requires
testing on a user's actual IDE. Use of repository instructions may increase
prompt overhead; net provider savings are not measured here.

References:
https://docs.github.com/en/copilot/reference/custom-instructions-support
https://docs.github.com/en/copilot/reference/customization-cheat-sheet
https://docs.github.com/en/copilot/how-tos/copilot-in-your-ide/customize-copilot/extend-copilot-with-tools-and-context/extend-copilot-chat-with-mcp
