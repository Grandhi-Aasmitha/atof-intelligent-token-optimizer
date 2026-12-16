# Phase 19 - Universal Multi-Agent Integration

## Scope and evidence

ATOF uses one Windows runtime and one local optimization engine. The existing MCP server supports explicit caller-supplied evidence for Copilot, Codex and Claude; this does not by itself install a host connection or prove invocation. Native prompt interception, model consumption and provider savings are not established by MCP registration.

## Host capability matrix

| Assistant surface | Supported path | Connection evidence | Current boundary |
| --- | --- | --- | --- |
| Copilot in VS Code | Existing extension tool and approved MCP | Host tool discovery and recorded invocation are separate signals | No private prompt interception |
| Copilot in IntelliJ | Existing managed runtime MCP onboarding | Registration is not tool discovery | Host chooses tools |
| Codex CLI | Local MCP stdio via documented Codex CLI | Registration, `tools/list`, and `tools/call` are recorded separately | Cloud/sandbox sessions without loopback access are unsupported |
| Codex IDE | Same local Codex MCP configuration as CLI | Registration, discovery, and invocation are recorded separately | IDE transport has not been live tested |
| Claude Code CLI | Local MCP stdio via documented Claude CLI | Registration, `tools/list`, and `tools/call` are recorded separately | Claude permissions remain authoritative |
| Claude Code IDE | Same user MCP configuration as CLI | Registration, discovery, and invocation are recorded separately | IDE transport has not been live tested |

All paths use the same shared ON/OFF policy, registry, feature engine and dashboard. Grants remain scoped to approved project files. The registered client identity, not a request-provided agent label, supplies attribution. Tool results are estimates and are not evidence of model consumption or provider savings.

The capability endpoint (`/v1/agents/capabilities`) reports the path contracts and current local CLI availability signal. The Control Center reports currently registered clients and server-observed discovery/invocation. A registration may appear as available before any host has discovered the tool. Current Codex and Claude minimum host versions are **not tested**; the host CLI must support the documented MCP commands. Copilot version and IDE compatibility remain governed by the Phase 17/18 extensions.

## Local Codex and Claude Code setup

From the VS Code ATOF Control Center or IntelliJ ATOF tool window, choose **Connect Codex** or **Connect Claude Code**. ATOF requires the packaged Team Edition runtime, one trusted local project, and a reviewed list of 1–256 explicit files. The IDE invokes the installed host CLI using argument arrays (no shell) and the host's documented MCP setup. Codex uses `codex mcp add <name> -- <runtime> mcp --id <client>`; Codex CLI and IDE use the same local Codex configuration. Claude Code uses `claude mcp add --scope user --transport stdio <name> -- <runtime> mcp --id <client>`. Setup checks the host's MCP list after registration. It does not infer discovery or invocation from the registration.

These command forms follow the host documentation: [Codex MCP](https://developers.openai.com/codex/mcp) and [Claude Code MCP](https://code.claude.com/docs/en/mcp). Host configuration remains controlled by each host and its approval model.

The local runtime CLI also provides `ATOF-Runtime.exe agent-onboard --help` for support diagnostics. Disconnect the individual Codex or Claude surface from the same IDE. It removes only the deterministic ATOF server name for that workspace and revokes that client's grant. Other agents, MCP servers, authentication, and local reports remain in place.

## Shared runtime and policy

The IDE discovers the installed runtime manifest and checks its identity, service port and version before onboarding. Codex and Claude stdio processes invoke the same installed executable and loopback service. A suspended runtime stays suspended; setup reports the condition and the user can select **Start or Resume Runtime**. No workspace-provided executable is launched. All candidates use the existing centralized feature registry and engine. The shared ON/OFF setting applies to all MCP clients. OFF blocks optimization and returns guidance to use the agent normally; it does not disable the agent.

## Verify, dashboard and notifications

Use **Verify ATOF** for the packaged offline Phase 13 feature, selection, policy and fidelity checks. The report also shows current agent registration, discovery, invocation, candidate and adapter-output evidence from local server activity. It makes no paid model call and synthetic checks do not become native agent activity. The dashboard's **AI agent connections** panel shows seven individual surfaces. Activity rows include the registered client/surface; request analytics remain agent-filterable. IDE notifications include Codex, Claude Code or Copilot and are limited to fresh, reducing candidates. They link to the local report and say model use and billed savings are unverified. Disable notifications in the IDE control if preferred.

## Troubleshooting

- **Agent CLI not detected:** install/update the local Codex or Claude Code CLI and restart the IDE so its process inherits the updated PATH.
- **Runtime missing, suspended or incompatible:** repair the Team Edition installer or use **Start or Resume Runtime**. Setup does not fall back to system Python.
- **Workspace is untrusted, remote or cloud-hosted:** open a trusted local workspace. The stdio bridge requires local loopback access; remote/sandbox transports are unsupported.
- **MCP entry already exists:** inspect the exact generated `atof-<surface>-<workspace>` entry in the host's own MCP list. ATOF will not replace a conflicting entry; remove it with the host's MCP CLI after review, then retry.
- **Registered but no discovery:** use the host's MCP list/status and restart its local session if needed. Registration alone is not evidence that a session loaded the server.
- **Discovery but no invocation:** confirm the agent is allowed to call the ATOF tool, then use a task that needs approved evidence. Agent tool selection remains under the host and user permissions.
- **No reduction / blocked evidence:** review the local dashboard reason. ATOF may reject sensitive, unsupported, empty or changed files; this leaves normal agent use available.
- **Disconnect unavailable because host CLI is missing:** install the corresponding CLI to remove its own host configuration, then disconnect again so ATOF also revokes the grant. Until removal completes, authorization is retained.

## Live acceptance runbook and current status

For each actual-host scenario, use a disposable trusted local project with synthetic non-sensitive files. Record date, host/IDE version, runtime version/ID, client ID, registration result, `initialize`, `tools/list`, `tools/call`, candidate result, emitted response, and ON/OFF state. Use a normal host task to check discovery and invocation; inspect the local dashboard and confirm distinct agent attribution. Repeat with global OFF and confirm a normal non-ATOF agent request still works. Connect multiple hosts and confirm one runtime ID/port. Disconnect one host and verify the other grant still works. Keep screenshots or host logs only under the user's normal retention policy, with secrets and source removed.

Status at implementation time: automated host-CLI mocks and protocol tests can validate command construction, registry attribution, policy, and rollback. No authenticated Copilot, Codex, or Claude host session was available for live acceptance here. Level 3 model consumption and Level 4 matched provider usage are **NOT_TESTED**. The user must complete Scenarios 1–11 in the supplied Phase 19 acceptance plan on hosts with normal authentication; no result should be inferred from tests or MCP listings.

## Security and privacy

ATOF requests an explicit allowlist of project files, reuses the existing path/reparse checks, sensitive-data guardrails, expiry and revocation, and per-call local authorization. The host entry contains only the local server command and registered client ID; the bridge credential is protected in the per-user ATOF store. Subprocesses use argument arrays, no shell, timeouts and bounded output. ATOF does not read host login state, alter host permission rules, persist evidence in analytics, send telemetry, or configure Azure, cloud endpoints, or the optional Codex gateway.

## Verification and limitations

The existing Verify ATOF command runs offline Phase 13 checks without paid model calls. Registration, discovery, invocation, candidate preparation, adapter delivery, independent model consumption and provider usage must remain separate statuses. CLI-only users can review activity in the common local dashboard. No raw prompt or source evidence is stored in analytics.

Automated tests and successful package builds establish only their respective unit/build contracts. Live Copilot, Codex, Claude Code, Level 3 model consumption and Level 4 provider usage require actual host evidence. Do not claim these results without that evidence. The implementation checkout has not yet produced new Phase 19 Windows installer, VSIX or IntelliJ ZIP release artifacts; those are CI package outputs after the push.
