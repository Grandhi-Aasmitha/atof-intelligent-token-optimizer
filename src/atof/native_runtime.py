"""Workspace-approved Copilot hook bridge. No execution or model calls.

Adapted from the consolidated ATOF 2026-11-23 hook contracts. Hook outputs
are candidate replacements, never proof of host acceptance or provider usage.
"""
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from .models import OptimizeRequest, FeatureDecision
from .service import optimize
from .legacy.tokens import estimate_text
from .analytics import record
from .universal_security import SENSITIVE as _SENSITIVE, contains_sensitive
from .security_guard import INDIRECT
from .delivery import finalize, policy_enabled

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

_ERROR = re.compile(r"(?m)^(?:\s*[\w.]+(?:Error|Exception):|Traceback \(most recent call last\):|ERROR[: ])")
_CASE = re.compile(r"^(\S+::[^\r\n]+?)\s+PASSED(?:\s+\[\s*\d+%\])?\s*$")
_SUMMARY = re.compile(r"^=+\s*(\d+) passed(?:,\s*\d+ warnings?)?\s+in\s+[\d.]+s\s*=+\s*$")
_COLLECTED = re.compile(r"^(?:collecting \.\.\. )?collected (\d+) items?\s*$")
_FAILURE = re.compile(r"\b(?:FAILED|ERROR|Traceback|AssertionError|skipped|xfail|xpass)\b",re.I)
_FOOTER = re.compile(r"(\r?\n<shellId: [\w.-]+ completed with exit code 0>[ \t\r\n]*)\Z")
_TERMINALS = {"bash","powershell","run_in_terminal","terminal","shell"}
_TASKS = {"test_output":"Analyze test results", "error_output":"Analyze error diagnostics"}

def enabled():
    return policy_enabled("copilot")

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

# Recognize only a known generated date wrapper, never arbitrary attachments.
_DATE = re.compile(r"(?:[ \t\r\n]*<current_datetime>[^<>\r\n]{1,128}</current_datetime>[ \t\r\n]*)")
_LOG_HEADER = re.compile(r"(?i)((?:Analyze the following (?:application )?error log(?: and (?:explain|identify) the root cause)?|Identify the root cause of the following (?:application )?error log|Diagnose the following (?:application )?error log):\r?\n\r?\n)(.+)",re.S)
_BENIGN = re.compile(r"(?i)(?:heartbeat ok|health check passed|health check ok|INFO[: ]+heartbeat ok|INFO[: ]+health check passed)")

def typed_prompt(task, transformed):
    if not task or not transformed or contains_sensitive(transformed) or INDIRECT.search(transformed):return None
    prefix=suffix=""
    if task!=transformed:
        if transformed.count(task)!=1:return None
        prefix,suffix=transformed.split(task,1)
        if not ((not prefix or _DATE.fullmatch(prefix)) and (not suffix or _DATE.fullmatch(suffix))):return None
        if prefix and suffix:return None
    match=_LOG_HEADER.fullmatch(task)
    if not match:return None
    header,body=match.groups()
    lines=body.splitlines()
    if (len(lines)<4 or not all(_BENIGN.fullmatch(x) for x in lines[:-1])
        or len(set(lines[:-1]))!=1
        or not re.fullmatch(r"[\w.]+(?:Error|Exception): [^\r\n]{1,500}",lines[-1])):return None
    return prefix,header,body,suffix

def process(event: NativeEvent):
    if not enabled(): return {"hook_output":{},"reason":"disabled_or_unavailable"}
    meta={"session_ref":event.session_ref,"workspace_ref":event.workspace_ref,"event_name":event.event,"turn_ref":event.turn_ref}
    def finish(result,reason,output=None):
        if not enabled(): return {"hook_output":{},"reason":"disabled_or_unavailable"}
        meta["reason"]=reason
        if output is None:result.report.delivery_status="observed_only"
        # Analytics are advisory; an unavailable DB must not break the hook.
        import sqlite3
        receipt=None
        try:
            stored=record(result,native=meta)
            if stored and output:
                from .delivery_receipts import issue
                receipt=issue(result.report.request_id,"native_hook")
        except (OSError,ValueError,RuntimeError,sqlite3.Error):pass
        reply={"hook_output":output or {},"reason":reason,"request_id":result.report.request_id,
                "model_consumption_verified":False,"provider_savings_verified":False}
        if receipt:reply["handoff_receipt"]=receipt
        return reply
    def observe(reason,task=None):
        result=optimize(OptimizeRequest(task=task or event.event,agent="copilot",execute=False,delivery_mode="observe_only"),
                        transport="vscode_chat_tool",source_kind="agent_tool",record_metrics=False)
        return finish(result,reason)
    if event.event=="userPromptSubmitted":
        return observe("prompt_observed",event.task if event.task.strip() else None)
    if event.event=="userPromptTransformed":
        original=event.transformed_prompt
        parts=typed_prompt(event.task,original)
        if parts is None:
            # Keep the existing typed evidence route first. For ordinary
            # prose, use only an exact user span with a known date wrapper.
            from .native_prompt import compact_user_prompt
            task=event.task
            replacement=compact_user_prompt(task)
            if (replacement and original and original.count(task)==1
                    and not contains_sensitive(original) and not INDIRECT.search(original)):
                prefix,suffix=original.split(task,1)
                if ((not prefix or _DATE.fullmatch(prefix)) and (not suffix or _DATE.fullmatch(suffix))
                        and not (prefix and suffix)):
                    result=optimize(OptimizeRequest(task=task,agent="copilot",execute=False,delivery_mode="observe_only"),
                                    transport="vscode_chat_tool",source_kind="agent_tool",record_metrics=False)
                    r=result.report
                    feature="core.prompt"
                    candidate=prefix+replacement+suffix
                    r.decisions=[FeatureDecision(feature_id=feature,status="executed",reason="native_courtesy_opener_removed",
                                                estimated_before=estimate_text(original),estimated_after=estimate_text(candidate))]
                    r.executed_features=[feature];r.executed_feature=feature;r.engine="NativePromptCourtesyAdapter"
                    r.fidelity_status="passed"
                    gate=finalize(result,original,candidate,eligible=True,enabled=enabled(),
                                  accepted_status="payload_returned_to_client",rejected_status="observed_only")
                    if gate.accepted and not contains_sensitive(gate.payload) and not INDIRECT.search(gate.payload):
                        return finish(result,"transformed_prompt_replacement_prepared",{"modifiedTransformedPrompt":gate.payload})
                    from .delivery import discard
                    discard(result,"native_prompt_guard")
                    return finish(result,"no_safe_reducing_transformed_prompt")
            return observe("native_prompt_preserved_no_safe_typed_parts",event.task if event.task.strip() else None)
        prefix,header,body,suffix=parts
        result=optimize(OptimizeRequest(task=header.strip(),agent="copilot",error_output=body),
                        transport="vscode_chat_tool",source_kind="agent_tool",record_metrics=False)
        r=result.report
        candidate=result.optimized_context
        gate=finalize(result,original,prefix+header+candidate+suffix if candidate else None,
                      eligible=True,enabled=enabled(),accepted_status="payload_returned_to_client",
                      rejected_status="observed_only")
        if not gate.accepted:
            return finish(result,"no_safe_reducing_transformed_prompt")
        if contains_sensitive(gate.payload) or INDIRECT.search(gate.payload):
            from .delivery import discard
            discard(result,"unsafe_output")
            return finish(result,"unsafe_output_preserved")
        return finish(result,"transformed_prompt_replacement_prepared",{"modifiedTransformedPrompt":gate.payload})
    if event.event!="postToolUse":
        return observe("tool_failure_preserved" if event.event=="postToolUseFailure" else "lifecycle_observed")
    if event.tool.lower() not in _TERMINALS or not event.successful or not event.result:
        return observe("unsupported_or_non_successful_tool_result")
    if contains_sensitive(event.result):return observe("sensitive_evidence_preserved")
    if INDIRECT.search(event.result):return observe("untrusted_instruction_pattern_preserved")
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
    gate=finalize(result,event.result,candidate+footer if candidate else None,
                  eligible=True,enabled=enabled(),accepted_status="payload_returned_to_client",
                  rejected_status="observed_only",rejection_reason="native_replacement_guard")
    if gate.accepted and (contains_sensitive(gate.payload) or INDIRECT.search(gate.payload)):
        from .delivery import discard
        discard(result,"unsafe_output")
        return finish(result,"unsafe_output_preserved")
    if gate.accepted:
        return finish(result,"replacement_prepared",{"modifiedResult":{"resultType":"success","textResultForLlm":gate.payload}})
    return finish(result,"no_safe_reducing_replacement")
