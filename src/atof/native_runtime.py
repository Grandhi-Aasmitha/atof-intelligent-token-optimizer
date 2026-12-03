"""Workspace-approved Copilot hook bridge. No execution or model calls.

Adapted from the consolidated ATOF 2026-11-23 hook contracts. Hook outputs
are candidate replacements, never proof of host acceptance or provider usage.
"""
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from .core.models import OptimizeRequest, FeatureDecision
from .control import snapshot
from .core.service import optimize
from .legacy.tokens import estimate_text
from .analytics import record
from .delivery import choose, discard

class NativeEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event: Literal["sessionStart","userPromptSubmitted","userPromptTransformed","postToolUse","postToolUseFailure","sessionEnd"]
    session_ref: str = Field(pattern=r"^[0-9a-f]{64}$")
    workspace_ref: str = Field(pattern=r"^[0-9a-f]{64}$")
    turn_ref: str | None = Field(default=None,pattern=r"^[0-9a-f]{64}$")
    task: str = Field(default="",max_length=20000)
    transformed_prompt: str | None = Field(default=None,max_length=300000)
    tool: str = Field(default="",max_length=128)
    command: str = Field(default="",max_length=20000)
    result: str = Field(default="",max_length=300000)
    successful: bool = False

_SENSITIVE = re.compile(r"(?i)-----BEGIN .*PRIVATE KEY-----|(?:password|api[_ -]?key|access[_ -]?token|secret)\s*[:=]\s*\S+|authorization\s*:\s*bearer|gh[pousr]_[A-Za-z0-9]{20,}")
_ERROR = re.compile(r"(?m)^(?:\s*[\w.]+(?:Error|Exception):|Traceback \(most recent call last\):|ERROR[: ])")
_CASE = re.compile(r"^(\S+::[^\r\n]+?)\s+PASSED(?:\s+\[\s*\d+%\])?\s*$")
_SUMMARY = re.compile(r"^=+\s*(\d+) passed(?:,\s*\d+ warnings?)?\s+in\s+[\d.]+s\s*=+\s*$")
_COLLECTED = re.compile(r"^(?:collecting \.\.\. )?collected (\d+) items?\s*$")
_FAILURE = re.compile(r"\b(?:FAILED|ERROR|Traceback|AssertionError|skipped|xfail|xpass)\b",re.I)
_FOOTER = re.compile(r"(\r?\n<shellId: [\w.-]+ completed with exit code 0>[ \t\r\n]*)\Z")
_TERMINALS = {"bash","powershell","run_in_terminal","terminal","shell"}
_TASKS = {"test_output":"Analyze test results", "error_output":"Analyze error diagnostics"}

def enabled():
    state=snapshot()
    return state["available"] and state["settings"]["enabled"]

def terminal_body(value):
    match=_FOOTER.search(value)
    body,footer=(value[:match.start()],match.group()) if match else (value,"")
    if "<shellId:" in body or body.lstrip().startswith(("{","[")) or "\x00" in body:
        return None
    return body,footer

def passing_pytest(body):
    """Keep every case identifier, summary and non-case line."""
    if _FAILURE.search(body): return None
    lines=body.splitlines(keepends=True)
    cases=[(i,_CASE.fullmatch(line.rstrip("\r\n"))) for i,line in enumerate(lines)]
    cases=[(i,m) for i,m in cases if m]
    summaries=[m for line in lines if (m:=_SUMMARY.fullmatch(line.strip()))]
    if len(cases)<2 or len(summaries)!=1 or int(summaries[0][1])!=len(cases): return None
    if any(int(m[1])!=len(cases) for line in lines if (m:=_COLLECTED.fullmatch(line.strip()))):return None
    if len({m[1] for _,m in cases})!=len(cases):return None
    indexes=[i for i,_ in cases]
    if indexes!=list(range(indexes[0],indexes[-1]+1)):return None
    replacement="ATOF: all listed test cases PASSED:\n"+"\n".join(m[1] for _,m in cases)+"\n"
    return "".join(lines[:indexes[0]])+replacement+"".join(lines[indexes[-1]+1:])

def process(event: NativeEvent):
    if not enabled(): return {"hook_output":{},"reason":"disabled_or_unavailable"}
    meta={"session_ref":event.session_ref,"workspace_ref":event.workspace_ref,"event_name":event.event,"turn_ref":event.turn_ref}
    def finish(result,reason,output=None):
        if not enabled(): return {"hook_output":{},"reason":"disabled_or_unavailable"}
        meta["reason"]=reason
        if output is None:result.report.delivery_status="observed_only"
        record(result,native=meta)
        return {"hook_output":output or {},"reason":reason,"request_id":result.report.request_id,
                "model_consumption_verified":False,"provider_savings_verified":False}
    def observe(reason,task=None):
        result=optimize(OptimizeRequest(task=task or event.event,agent="copilot",execute=False,delivery_mode="observe_only"),
                        transport="vscode_chat_tool",source_kind="agent_tool",record_metrics=False)
        return finish(result,reason)
    if event.event=="userPromptSubmitted":
        return observe("prompt_observed",event.task if event.task.strip() else None)
    if event.event=="userPromptTransformed":
        # Only an explicit diagnostic request and strictly recognized plain log.
        # Never touch host-added attachments, instructions, arbitrary prose or code.
        original=event.transformed_prompt
        if not original or original!=event.task or _SENSITIVE.search(original):
            return observe("native_prompt_preserved_no_safe_typed_parts",event.task if event.task.strip() else None)
        match=re.fullmatch(r"(?i)(Analyze the following (?:application )?error log(?: and (?:explain|identify) the root cause)?:\r?\n\r?\n)(.+)",original,re.S)
        if not match:return observe("native_prompt_preserved_no_safe_typed_parts",event.task)
        header,body=match.groups()
        lines=body.splitlines()
        if len(lines)<4 or not all(re.fullmatch(r"heartbeat ok",x,re.I) for x in lines[:-1]) or not re.fullmatch(r"[\w.]+(?:Error|Exception): [^\r\n]{1,500}",lines[-1]):
            return observe("native_prompt_preserved_no_safe_typed_parts",event.task)
        result=optimize(OptimizeRequest(task=header.strip(),agent="copilot",error_output=body),
                        transport="vscode_chat_tool",source_kind="agent_tool",record_metrics=False)
        r=result.report
        candidate=result.optimized_context
        gate=choose(original,header+candidate if candidate else None,eligible=True,
                    fidelity=r.fidelity_status,features=r.executed_features,
                    enabled=r.control_policy=="enabled" and enabled())
        if not gate.accepted:
            discard(result,gate.reason)
            return finish(result,"no_safe_reducing_transformed_prompt")
        r.original_estimated_tokens=gate.before
        r.optimized_estimated_tokens=gate.after
        r.estimated_reduction_tokens=gate.before-gate.after
        r.estimated_reduction_percent=round(100*(gate.before-gate.after)/gate.before,2)
        r.delivery_status="payload_returned_to_client"
        result.optimized_context=gate.payload
        return finish(result,"transformed_prompt_replacement_prepared",{"modifiedTransformedPrompt":gate.payload})
    if event.event!="postToolUse":
        return observe("tool_failure_preserved" if event.event=="postToolUseFailure" else "lifecycle_observed")
    if event.tool.lower() not in _TERMINALS or not event.successful or not event.result:
        return observe("unsupported_or_non_successful_tool_result")
    if _SENSITIVE.search(event.result):return observe("sensitive_evidence_preserved")
    parts=terminal_body(event.result)
    if parts is None:return observe("unknown_result_envelope_preserved")
    body,footer=parts
    if _ERROR.search(body):
        slot="error_output"
    elif re.search(r"\bpytest\b",event.command,re.I) and passing_pytest(body):
        slot="test_output"
    elif body.startswith("diff --git "):
        return observe("diff_preserved_without_verified_review_intent")
    else:return observe("no_recognized_safe_evidence")
    result=optimize(OptimizeRequest(task=_TASKS[slot],agent="copilot",**{slot:body}),
                    transport="vscode_chat_tool",source_kind="agent_tool",record_metrics=False)
    r=result.report
    candidate=result.optimized_context
    if slot=="test_output":
        candidate=passing_pytest(body)
        feature="coding.test_log"
        before,after=estimate_text(body+footer),estimate_text((candidate or body)+footer)
        if candidate and after<before:
            r.decisions=[FeatureDecision(feature_id=feature,status="executed",reason="native_all_pass_identifiers_preserved",estimated_before=before,estimated_after=after)]
            r.executed_features=[feature];r.executed_feature=feature;r.engine="NativeTestLogEngine"
            r.fidelity_status="passed"
        else:candidate=None
    gate=choose(event.result,candidate+footer if candidate else None,eligible=True,fidelity=r.fidelity_status,
                features=r.executed_features,enabled=r.control_policy=="enabled" and enabled())
    if gate.accepted:
        r.original_estimated_tokens=gate.before
        r.optimized_estimated_tokens=gate.after
        r.estimated_reduction_tokens=r.original_estimated_tokens-r.optimized_estimated_tokens
        r.estimated_reduction_percent=round(100*r.estimated_reduction_tokens/r.original_estimated_tokens,2)
        r.delivery_status="payload_returned_to_client"
        result.optimized_context=candidate+footer
        return finish(result,"replacement_prepared",{"modifiedResult":{"resultType":"success","textResultForLlm":candidate+footer}})
    discard(result,"native_replacement_guard")
    return finish(result,"no_safe_reducing_replacement")
