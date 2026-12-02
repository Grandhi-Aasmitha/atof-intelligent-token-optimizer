# Universal ATOF — Copilot-first preview

Base revision: `1006ee3de41178eb710893bbf913a0ac482715d5`, branch `feature/phase-1-foundation`, repository `Grandhi-Aasmitha/atof-intelligent-token-optimizer`. This update adds files only to that base revision. It does not configure enterprise GitLab or Azure DevOps. Pull the feature branch to obtain the complete repository with the universal update.

## Architecture

```
 VS Code Copilot            IntelliJ Copilot
         |                         |
   native MCP client        native MCP client
         |     ATOF bearer         |
         +-----------+-------------+
                     v
     localhost:8081/mcp (one Python process)
       registration + workspace file allowlist
       bounded read-only context retrieval
                     |
       existing ATOF intent/planner/engines
       shared delivery guard + global ON/OFF
                     |
       smaller authorized candidate or original
                     |
       returns to requesting Copilot host
                     |
       host decides if/when to use model context

       metadata -> existing /dashboard
                -> /universal and /v1/universal/status
```

No mandatory ATOF VSIX, JetBrains JAR/ZIP, Maven, or additional optimization engine is required for this MCP path. Keep the existing optional IDE integrations and other hybrid paths intact; avoid registering duplicate ATOF tools during acceptance tests. Native VS Code hooks are a separate optional supported path and do not make IntelliJ hooks available. No Copilot login credentials or provider keys are needed by this service. Copilot retains normal account, subscription, model and billing.

### Implemented in this overlay
- One loopback JSON-response Streamable HTTP MCP endpoint with stateless, legacy 2025 protocol negotiation (2025-03-26, 2025-06-18, 2025-11-25). No SSE stream or session IDs; GET/DELETE return 405. It uses a bounded JSON-RPC subset; newer protocol, official Python MCP SDK migration and compatibility testing remain open.
- `atof_status` and `atof_read_context`. The latter accepts file paths rather than content to avoid first sending a full log or source through the LLM. One saved log/diff or 1–8 source files, max 300 KB total. No shell execution, broad repository crawling, network retrieval or provider calls.
- Explicit client and project file allowlist registration, random per-client bearer credential, SHA-256 hash in local registry, per-request authentication and revocation, loopback host/peer/Origin checks, path/extension restrictions, symlink/reparse/hardlink rejection, bounded UTF-8 reads, basic sensitive-pattern detection. Secret-pattern checks are not a complete DLP solution. Use only trusted, approved files; the local OS account is the trust boundary, not an enterprise multi-tenant security boundary. Windows race/reparse behavior still needs validation.
- Existing ATOF `optimize` + `delivery.choose` called directly through `mcp_explicit`. Existing 48-feature catalog and policy preserved. Only eligible executable features run. Candidate metrics are local estimates, not provider usage. Original evidence retained when candidate is unsafe/nonreducing; OFF returns a small bypass message without reading evidence. Copilot can choose normal IDE tools; MCP cannot force tool selection or intercept every request.
- Existing `/dashboard` stays unchanged, `/universal` adds per-registration activity and `/v1/universal/status` exposes recent metadata. Client IDs are labels, not verified IDE identity. Existing analytics DB retains accepted reductions. Registry stores workspace paths/allowlists and up to 2,000 metadata-only events even if main analytics is disabled; all remain on the local user's machine. Use non-sensitive client IDs. No source text, prompt contents or raw token retained in telemetry. Do not commit runtime state.

## Local setup (Windows)

1. Stop the previous ATOF backend on port 8081 with Ctrl+C. Pull the feature branch into the existing checkout. Review changes.
2. Install once in a local trusted checkout:

```powershell
.\scripts\Install-ATOFUniversal.ps1 -Verify
```

This installs existing dependencies into `.venv` and runs regression. If scripts are blocked, follow organizational policy; do not bypass execution policy. Equivalent commands: `py -3.11 -m venv .venv`, then `& .\.venv\Scripts\python.exe -m pip install -e '.[dev]'`. Optional `-AutoStart` creates a per-user scheduled logon task, not a system service; it does not change execution policy or overwrite an existing task. Installer and logon task are unverified on Windows. A signed MSI/EXE, managed upgrades, and unattended enterprise deployment remain release work.

3. Start one service:

```powershell
.\scripts\Start-ATOFUniversal.ps1 -Port 8081
```

Equivalent: `& .\.venv\Scripts\python.exe -m atof.universal_cli serve --port 8081`. This uses the existing API app plus the MCP routes; the old `scripts/start_atof.py` still starts the old API only. Do not run both on the same port. Verify `http://127.0.0.1:8081/universal` and `http://127.0.0.1:8081/dashboard`.

## Onboarding (once per approved project and client)

Create a harmless fixture in the project you wish to test:

```powershell
$Workspace = (Get-Location).Path
$logs = @('heartbeat ok') * 150
$logs += 'RuntimeError: database unavailable'
Set-Content -LiteralPath (Join-Path $Workspace 'application.log') -Value $logs -Encoding utf8
```

From the ATOF checkout, approve the explicit project and file allowlist. If the target is elsewhere, set `$Workspace` to its absolute path. Add more `--allow` arguments after review as needed. Approval is not based on untrusted model-provided paths. Duplicate client IDs fail; revoke and recreate to change scope or rotate a token. The credential appears once in a private terminal; never paste it into chat, GitLab, work items, pipeline logs or screenshots.

```powershell
$Python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
& $Python -m atof.universal_cli approve --ide vscode --id vs-demo --workspace $Workspace --allow application.log --shared-copilot --confirm
& $Python -m atof.universal_cli approve --ide intellij --id ij-demo --workspace $Workspace --allow application.log --confirm
```

### VS Code (current shared Copilot harness)
Use **Chat: Open Customizations → MCP Servers** in the intended session, then add the HTTP server in **Copilot Global** (native user MCP config, typically `~/.copilot/mcp-config.json`, or `$COPILOT_HOME/mcp-config.json`). Merge the generated `mcpServers` entry without overwriting existing servers. Its header references a unique `ATOF_MCP_TOKEN_...` environment variable; set the exact generated variable in the trusted VS Code host environment before starting VS Code, using the private credential from the previous command. In PowerShell you can use `Read-Host -AsSecureString` and temporarily convert to the environment value for a new local process; do not put it in the command history, repository, shared workspace config or user-wide environment unless policy permits. Fully close VS Code before launching from the environment so an existing process cannot reuse stale variables. This is a private local secret, not the GitHub PAT. The native harness does not read editor-only input prompts. For older editor-managed MCP, omit `--shared-copilot` to generate the legacy `servers` + password input template; do not use it as native harness configuration.

### IntelliJ IDEA
Install/enable GitHub Copilot and sign in as usual. Open Copilot Chat in Agent mode → Configure MCP Server → Add MCP Tools. Merge the generated `servers` entry into its personal `mcp.json` with the same URL. Replace the placeholder inside `requestInit.headers.Authorization` with the IntelliJ-specific ATOF token. The documented header format accepts a bearer, but whether the installed plugin uses a private local file or supports a credential store must be checked. A personal file is not a secure secret store. Do not put a literal token into any project-shared file; if organizational policy forbids such local static credentials, stop and implement an approved secure secret-storage/OAuth flow before proceeding.

Both clients require native MCP approval, correct plugin versions and organization's MCP policy permission. Registration is not proof of connection. Scope is per registration and must not be reused across untrusted projects.

### Acceptance steps
1. Turn ON in the existing dashboard. Start MCP on each IDE and verify tool discovery; `/universal` should show `initialize`/`tools_list` events for the appropriate registered client.
2. First diagnostic prompt: `Use the ATOF MCP tool to read application.log as an error log and explain the root cause. Do not modify files.` The request should carry the path, not contents. This verifies explicit invocation, not automatic selection.
3. Next use normal Copilot Chat without the tool name: `Analyze application.log and identify the root cause. Do not modify files.` Optional `configurations/copilot-instructions.example.md` guidance may be merged into approved project instructions; do not duplicate it or change permissions. Verify an actual `atof_read_context` tool call before a raw read. If the tool is not selected, automatic integration has not passed.
4. Verify `candidate_returned`, before/after estimates, feature ID and matching ATOF request ID in `/universal` and the existing dashboard. Inspect host debug/model-facing tool result where available; if the original was already read or reduced output not used, do not claim savings.
5. Repeat with ATOF OFF in a fresh chat. MCP must return a bypass message and not read the file. Capture complete session input, output and cache counts where the host exposes them; match model, task, files, settings, permissions and repeat order AB/BA. A positive candidate delta is not provider-billed savings. No automatic provider receipt collection is added for IntelliJ. Optional local host journal import remains available from the base project where supported.
6. Revoke when finished: `& $Python -m atof.universal_cli revoke --id vs-demo` and same for `ij-demo`; remove only your ATOF entries from the IDE. The registry retains metadata history until rotated/deleted locally after service stop. To remove logon startup, review `Get-ScheduledTask -TaskName ATOF-Universal-Local`, then run `Unregister-ScheduledTask -TaskName ATOF-Universal-Local -Confirm` if desired.

## GitLab and Azure DevOps

Keep this code, tests, configuration templates and versioned technical docs in one approved private GitLab repository. Azure Boards, Wiki, CI/CD and Test Plans track work and releases. Pipeline template `pipelines/azure-universal-validation.yml` is a steps template intended to run after an approved checkout of a pinned GitLab commit. It runs tests, publishes JUnit and executes existing controlled review. It does not configure GitLab access, trigger webhooks, sign packages or deploy; those depend on your enterprise ADO setup. A parent Azure Repos pipeline orchestration project may be necessary for YAML. Use an approved self-hosted agent with private GitLab access, workload/service credentials, versioned artifacts, security scanning and manual release approval. Do not copy secrets from the personal repo or use GitHub/GitLab access tokens for Copilot runtime.

## Release gate
- Run full suite from base checkout; the overlay's controlled HTTP tests alone are insufficient.
- Validate MCP negotiation on the installed IDE versions and consider migration to official MCP SDK/newest supported protocol. Verify Windows onboarding and file-system boundary checks.
- Test live Copilot tool discovery, automatic invocation, quality, model-facing consumption and matched total token usage in each IDE independently.
- Enterprise remote service, TLS/OAuth/Entra ID, user isolation, centralized storage and secure deployment are not implemented. Do not expose this loopback app through a proxy or container public listener.

References: https://code.visualstudio.com/docs/agents/reference/mcp-configuration ; https://docs.github.com/en/copilot/how-tos/copilot-in-your-ide/customize-copilot/extend-copilot-with-tools-and-context/extend-copilot-chat-with-mcp ; https://modelcontextprotocol.io/specification/2025-11-25/basic/transports

## Guided plugin onboarding (0.10.0)
Prefer the [one-time setup guide]( UNIVERSAL_PLUGIN_SETUP.md ) for the shared backend and credential-free local bridge. The manual HTTP setup above remains optional.
