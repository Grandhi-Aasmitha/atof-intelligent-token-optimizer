# Reference implementation comparison and acceptance gates

Reference: user-supplied adaptive-token-optimization-framework-feature-core-token-optimization.zip.
Reviewed prompt_optimizer.py, copilot_hook.py, copilot_setup.py, agent_runtime.py,
subscription_gateway.py, codex_usage.py and the archived
CODING_SESSION_62123_INVESTIGATION, BLM9_CODEX_LIVE_COMPARISON and
ATOF_COPILOT_MODEL_FACING_DELIVERY reports. The archive reports 66 completed
Codex gateway requests, 16 transformed (one fresh diff reduction and 15
canonical history reapplications), and a separate workspace candidate estimate
9,217 -> 2,474. This is not independent evidence of matched provider savings.
The archived consolidated validation explicitly marks live Copilot/Codex and
provider savings unverified.

## Concrete integration defects

- Managed Copilot hooks previously overwrote the project root with the
  runtime directory and hardcoded LOCALAPPDATA even for legacy Core Windows.
  Use the same managed runtime resolver/identity and retain the project root.
- Both IDE agent setup and backend accepted only frozen agent onboarding.
  The permitted managed Python runtime now uses -I -m atof.agent_onboard and
  registers the existing -I -m atof.universal_bridge stdio path.
- Native prompt hooks previously recognized only strict typed error-log
  evidence. Port the reference's narrow leading courtesy opener rule,
  preserving every remaining byte and known host date wrapper. No arbitrary
  paraphrasing, source/history/attachment rewrites. core.prompt is an existing
  structured candidate feature; this adds a conditional native hook route.
- OFF rechecked before hook output. A change cannot revoke a request after
  it leaves the process. No auth, policy, grant, dashboard or approval changes.

## Tests and live gate

Offline: exact output fixtures, installed Windows runtime + actual hook and
local engine, two workspace identities, OFF passthrough, existing regressions.
These do not invoke a live provider.

Live: install matching authorized runtime and IDE package. In VS Code connect
Copilot, enable automatic Copilot optimization for the trusted test project,
start a NEW Copilot harness chat and approve the configured hook. Test the
synthetic prompt "Could you please explain how the application validates
customer orders and identifies invalid quantities, and preserve the existing
calculation behavior without modifying any files." Inspect the official debug
view for userPromptTransformed and the exact accepted payload. Compare fresh
OFF/ON, same model, context, tools, cache and quality. Confirm workspace-scoped
ATOF Validation and actual host usage. A short or unsafe prompt may correctly
remain unchanged. Use only synthetic/non-sensitive evidence.

Codex and Claude: Connect from either IDE with the approved local host CLI and
workspace allowlist. Verify MCP discovery and invocation; this optimizes
retrieved context, not the native user prompt. For direct dispatch later,
evaluate the existing explicit Codex Responses gateway with approved separate
API credentials or controlled CLI/ACP adapter; no private authentication
forwarding or hidden provider reconfiguration. Claude needs its own supported
dispatch/usage contract. JetBrains ACP requires an explicitly configured agent.
The existing MCP setup does not intercept native IntelliJ prompts.

Official references: https://docs.github.com/en/copilot/reference/hooks-reference
(userPromptTransformed and modifiedResult, not command userPromptSubmitted),
https://code.visualstudio.com/docs/agent-customization/hooks,
https://www.jetbrains.com/help/ai-assistant/acp.html.

Do not merge into the team feature branch before live acceptance requested by
the maintainer. Local estimates are not billed savings.
