# Console-first validation gate

Scope: the existing owned VS Code Copilot model call and native MCP candidate
observations. This phase does not claim arbitrary prompt interception.
No browser dashboard is needed by either IDE. Retain historical browser
assets, analytics endpoints, and team reports for backward compatibility until
dependency and regression acceptance; do not remove optimization engines.

## Evidence contract
- Synthetic validation prints exact original and optimized JSON user messages.
  Normal requests never print raw prompt or selected source in the output log.
- Original/optimized token counts use the selected model countTokens API if
  available. Null means unavailable; engine estimates are separately named.
- Executed candidate features come from the accepted engine report. Features
  applied to confirmed dispatch are empty unless that changed payload was sent
  through the owned model API and a response returned.
- A single sendRequest is made. A known non-reducing tokenizer result sends
  original text instead. OFF sends unchanged text. No retry after failure.
- Model response is local API acknowledgement, not independent consumption
  proof or billed usage. Native MCP candidate results are not prompt dispatch.
- No prompt text added to analytics, no external telemetry. Synthetic only.
  Console can persist in IDE logs; never substitute real company data.

## Phase 1: local engine (no model call)
Use an authorized installed shared runtime. Enable ATOF, run "ATOF: Validate
Optimization Locally (Synthetic)", open View > Output > ATOF Validation.
Require unchanged task, exception and retry limit=3 preserved. Inspect
executed_features; engine estimates are not actual counts. OFF repeat;
original and candidate equal, no reducing features and no model dispatch.

## Phase 2: VS Code Copilot owned dispatch
Open trusted local test workspace, sign in to Copilot. Run "ATOF: Validate
Copilot Dispatch (Synthetic)", select an authorized model, approve one request.
Require dispatch_status=model_response_returned, selected_payload=optimized,
optimized_prompt_sent_to_model_api=true, count_source=selected_model_message_tokenizer
and positive sent_message_tokens_saved for a successful reducing run.
If counts unavailable, do not declare actual token savings. If original sent,
do not label optimized dispatch. Response must correctly identify the synthetic
connection failure and retry limit=3. OFF repeat in separate request with
same model, verify selected_payload=original, zero difference, empty applied
features. ATOF's own console cannot independently prove provider accounting.

## Phase 3: normal Copilot / IntelliJ / Codex / Claude MCP
Connect selected agent via current one-time onboarding, approve only a
synthetic file, request read-only diagnosis. Verify tool discovery then
invocation, candidate returned and host actual input via official debug view
where supported. IntelliJ View Validation Report and idea.log show local
candidate metadata, not original prompt interception. OFF repeat. No event
means no evidence. An agent choosing ordinary tools is not a test pass.
Do not consider the native prompt replaced based on MCP or hook registration.

## Phase 4: actual host/provider usage
For Copilot use Chat Debug view/Agent Debug Logs where supported; existing
Copilot journal import and matched_usage require explicit matching sessions.
For Codex use an authorized controlled codex exec --json evaluation, inspecting
turn.completed usage. Claude Code uses approved headless/Agent SDK result
usage. These are future controlled dispatch adapters, not implemented here.
For IntelliJ investigate an explicit ACP adapter for session/prompt and
session/update (do not claim interception of JetBrains native agents).
Measure multiple fresh matched OFF/ON runs (AB/BA), same model/workspace,
settings, available tools, cache regime and task, count input/output and
cached tokens separately. Preserve response quality against fixed assertions.
Keep host-reported usage separate from provider billing/attestation.
Never infer savings from estimated counts or the absence of usage fields.

Sources (reviewed 2026-12-11):
- https://code.visualstudio.com/api/extension-guides/ai/language-model
- https://code.visualstudio.com/api/references/vscode-api
- https://code.visualstudio.com/api/extension-guides/ai/ai-extensibility-overview
- https://github.com/microsoft/vscode-extension-samples/tree/main/chat-sample
- https://code.visualstudio.com/docs/agent-customization/hooks
- https://code.visualstudio.com/docs/agents/agent-troubleshooting/chat-debug-view
- https://docs.github.com/en/copilot/concepts/customizations/extensions
- https://www.jetbrains.com/help/ai-assistant/acp.html
- https://agentclientprotocol.com/protocol/v1/prompt-turn
- https://github.com/agentclientprotocol/codex-acp
- https://github.com/agentclientprotocol/claude-agent-acp
- https://developers.openai.com/codex/noninteractive
- https://code.claude.com/docs/en/headless

## Deployment gate
Existing authorized managed Python or signed runtime remains required. No
approval checks relaxed. Do not roll out to 30 users until clean IDE setup,
real agent dispatch, matched usage and quality acceptance are completed.
