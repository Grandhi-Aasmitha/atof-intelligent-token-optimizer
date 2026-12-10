"""Capability inventory derived from supported paths and observed evidence."""
import shutil
from .engines.registry import EngineRegistry
from .adapter_policy import AGENTS, MCP_AGENTS, SPECS, can_return_candidate

SURFACES = (
    {"id":"copilot_vscode","agent":"copilot","host":"VS Code Copilot",
     "transport":"extension_tool_and_mcp_stdio","hook_availability":"supported_optional",
     "minimum_tested_host_version":"1.105+","model_facing_delivery":"candidate_only"},
    {"id":"copilot_intellij","agent":"copilot","host":"IntelliJ Copilot",
     "transport":"mcp_stdio","hook_availability":"unsupported",
     "minimum_tested_host_version":"IntelliJ 252.* / 263.*","model_facing_delivery":"explicit_tool_result"},
    {"id":"codex_ide","agent":"codex","host":"Codex IDE extension",
     "transport":"mcp_stdio","hook_availability":"unsupported",
     "minimum_tested_host_version":"not_tested","model_facing_delivery":"explicit_tool_result"},
    {"id":"codex_cli","agent":"codex","host":"Codex CLI",
     "transport":"mcp_stdio","hook_availability":"unsupported",
     "minimum_tested_host_version":"not_tested","model_facing_delivery":"explicit_tool_result"},
    {"id":"claude_code_ide","agent":"claude","host":"Claude Code IDE integration",
     "transport":"mcp_stdio","hook_availability":"not_used_for_model_input_replacement",
     "minimum_tested_host_version":"not_tested","model_facing_delivery":"explicit_tool_result"},
    {"id":"claude_code_cli","agent":"claude","host":"Claude Code CLI",
     "transport":"mcp_stdio","hook_availability":"not_used_for_model_input_replacement",
     "minimum_tested_host_version":"not_tested","model_facing_delivery":"explicit_tool_result"},
)


def surface_capabilities(agent):
    values=[]
    for item in SURFACES:
        if item["agent"]!=agent:continue
        row=dict(item)
        command={"codex":"codex","claude":"claude"}.get(agent)
        detected=bool(command and shutil.which(command))
        row.update({"installed_host":"available" if detected else "unknown" if command is None else "not_detected",
                    "registration":"not_observed","registration_source":"local universal client registry",
                    "tool_discovery":"not_observed","tool_invocation":"not_observed",
                    "actual_usage_visibility":"unavailable","verification_status":"not_live_verified",
                    "unsupported_capabilities":["native prompt interception","provider usage verification"],
                    "authorized_evidence":"explicit project file grant",
                    "supported_optimization_paths":["explicit MCP tool result"],
                    "model_consumption_verified":False,"provider_token_savings_verified":False})
        values.append(row)
    return values

def capabilities(agent: str) -> dict:
    if agent not in AGENTS:
        raise ValueError('Unsupported agent')
    via_mcp = agent in MCP_AGENTS
    transport = 'mcp_explicit' if via_mcp else 'http_api' if agent == 'custom_api' else 'owned_adapter'
    return {
        'agent': agent,
        'surfaces': surface_capabilities(agent),
        'available_optimization_features': [x.feature_id for x in EngineRegistry().capabilities()],
        'integration': 'explicit_mcp_stdio_tool' if via_mcp else 'local_http_api' if agent == 'custom_api' else 'owned_api_preparation',
        'explicit_optimization_supported': can_return_candidate(agent, transport, 'return_payload'),
        'adapter_ids': [s.id for s in SPECS if s.agent == agent],
        'automatic_model_input_replacement_verified': False,
        'automatic_tool_result_substitution_verified': False,
        'model_consumption_verified': False,
        'provider_token_usage_available': False,
        'provider_token_savings_verified': False,
        'requires_caller_supplied_evidence': True,
        'notes': 'Explicit tool or owned API input only; model consumption and native connection are unverified.',
    }
