# Prompt optimization validation

## What ATOF currently changes

| Host path | Does ATOF replace model-facing prompt text? | What installation/setup is needed? |
| --- | --- | --- |
| VS Code: **ATOF: Ask AI with ATOF** | Yes. The extension prepares one prompt and submits that prompt once through the selected Copilot Language Model API. | Install the extension and approved runtime; select an available Copilot model and approve each request. This is a separate single-turn chat, not the normal Copilot chat transcript. |
| VS Code: normal Copilot Agent session | Yes, for eligible prompts when the opt-in ATOF `userPromptTransformed` hook is installed, enabled, and actually returns `modifiedTransformedPrompt`. The hook only rewrites safe, reducing candidates. | Install extension/runtime, enable the workspace hook, use the Copilot harness, and verify hook execution. The extension's MCP tools alone do not rewrite prompts. |
| VS Code: Codex or Claude Code MCP | No general prompt replacement. ATOF can offer tools or prepare a candidate when the agent invokes them. | Register/approve ATOF MCP with the chosen agent. Tool discovery or registration is not proof the tool was called. |
| IntelliJ: **ATOF: Ask AI with ATOF** | Yes, for the plugin-owned OpenAI or Gemini API request. ATOF prepares the input and the plugin sends that exact payload. | Install plugin/runtime, provide an approved provider API key to the IDE process, select a model, and approve each request. This is not the native Copilot, Codex, Claude, or AI Assistant conversation. |
| IntelliJ native Copilot, Codex, Claude, or JetBrains ACP agent | No. The current IntelliJ plugin has no hook into another agent's prompt submission. MCP is a tool channel; it cannot guarantee the agent calls ATOF before every request. | An ATOF ACP agent or a supported agent-side prompt hook/adapter would be required for automatic rewriting. ACP lets IntelliJ host compatible agents; it does not make an unrelated plugin a prompt interceptor. |

VS Code's Chat Participant API is an explicitly addressed participant, not a global interceptor. Microsoft's current migration guidance marks extension chat participants deprecated for the Copilot harness and recommends agent plugins, MCP tools, and extension tools for the applicable jobs. Copilot extension APIs add capabilities, tools, and commands; they do not by themselves replace every user prompt. VS Code agent hooks provide a supported mutation path through `userPromptTransformed`; command-hook output from `userPromptSubmitted` is not the reliable prompt-replacement mechanism. ATOF's current native hook uses the transformed-prompt event and only returns the replacement when its candidate gate accepts it.

JetBrains ACP is the standard way to run an ACP-compatible agent inside AI Assistant. It is an agent-hosting protocol, not a global interception API for Copilot or other built-in chats. Installing the ATOF IntelliJ plugin alone therefore cannot transform those native chats.

## Token measurements

- VS Code's owned Copilot path calls the selected model's `countTokens` for the complete original and prepared user messages when that model exposes the method. Those are model-reported message counts, excluding hidden agent/system context and provider billing adjustments. ATOF does not send a second generation request to count tokens.
- ATOF's general optimizer and native hook report local tokenizer estimates. Treat those as candidate measurements, not actual provider savings.
- The IntelliJ plugin currently reports ATOF's local estimates. It does not claim provider-measured savings. Its OpenAI/Gemini response parser does not yet expose comparable original and optimized usage receipts.
- A provider can report actual usage for a submitted request, but the original prompt was deliberately not submitted on the ON path. To measure causal provider savings, run matched ON/OFF requests with the same provider, model, task, context, and cache conditions, capture provider-reported input-token usage for each completed request, and independently check response quality. Never add the original prompt to a production request just to get a comparison count.

## Test steps

1. **Test the optimizer alone.** Start the approved local runtime, set optimization ON, run `python -m atof.cli --file examples/sample_request.json`, and inspect `executed_features`, `optimized_context`, and the clearly labeled local estimates. Repeat with `--diagnostics` to inspect feature decisions. This test makes no model request.
2. **Test Copilot in VS Code.** Run **ATOF: Ask AI with ATOF**, enter a task and (optionally) select authorized text, choose the Copilot model, and approve. Open **Output → ATOF Prompt Validation**. Confirm the original and optimized payloads, executed feature IDs, model-reported before/after counts if supported, and “delivery confirmed” only after a model response. Compare the response with the task and source.
3. **Test normal Copilot chat separately.** Enable ATOF's automatic Copilot hook, start a new Copilot Agent session, and send a prompt that includes enough safe repetitive/error context to make a reducing candidate. Check the Copilot hook execution details and ATOF activity diagnostics. A prepared candidate without `userPromptTransformed` hook execution and returned replacement is not a successful delivery.
4. **Test IntelliJ.** Use **ATOF: Ask AI with ATOF** and select OpenAI or Gemini. Review the IDE process console (or `idea.log` when launched from the IDE) for the selected agent/model, prompts, executed features, local estimates, and delivery confirmation after a response. This does not test the native IntelliJ AI Assistant chat.
5. **Compare ON and OFF.** Toggle ATOF using the IDE status control or **ATOF: Toggle Optimization**. Repeat the same request and evidence in the same host path. With OFF, expect the original payload and no executed optimization features. Compare actual token counts only where the selected model/provider reports them; otherwise label the comparison estimated/unavailable.
6. **Confirm delivery.** For the owned VS Code path, a returned answer confirms the extension's one `sendRequest` call received a model response. For the native Copilot hook, verify `userPromptTransformed` returned the replacement and inspect Copilot's Chat Debug/Agent Logs to confirm the model-facing content. For MCP paths, observe an actual ATOF tool invocation; registration alone is insufficient.
7. **Check meaning and usefulness.** Use a small synthetic task with a checkable answer, compare ON and OFF answers against the same acceptance criteria, and confirm required names, constraints, and output format remain intact. The local fidelity gate is conservative structural validation, not proof of semantic equivalence.

## Research references

- [VS Code AI extensibility overview](https://code.visualstudio.com/api/extension-guides/ai/ai-extensibility-overview)
- [VS Code agent hooks](https://code.visualstudio.com/docs/agent-customization/hooks)
- [VS Code migration guidance for chat participants](https://code.visualstudio.com/docs/agent-customization/migrate-customizations#replace-chat-participants)
- [VS Code Language Model Tools API](https://code.visualstudio.com/api/extension-guides/ai/tools)
- [GitHub Copilot hook reference](https://docs.github.com/en/copilot/reference/hooks-reference)
- [GitHub Copilot extensions](https://docs.github.com/en/copilot/concepts/customizations/extensions)
- [JetBrains ACP documentation](https://www.jetbrains.com/help/ai-assistant/acp.html)
- [Example open-source VS Code prompt optimizer](https://github.com/thavionai/optimize-pilot): explicitly uses a separate participant path and documents that it cannot rewrite arbitrary typed prompts in standard Copilot chat.
- [ACP registry](https://github.com/agentclientprotocol/registry): JetBrains uses a dedicated agent registry, illustrating that ACP integration installs/hosts agents rather than intercepting unrelated agent traffic.
