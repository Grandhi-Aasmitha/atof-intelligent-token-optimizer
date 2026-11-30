"""Shared final delivery guard for authorized, model-facing payloads.

The adapter owns envelope construction and the engine owns fidelity checks.
A positive local estimate alone never proves that a host accepted the payload.
"""
from dataclasses import dataclass
from .control import snapshot
from .legacy.tokens import estimate_text

def policy_enabled():
    s=snapshot()
    return s["available"] and s["settings"]["enabled"]

@dataclass(frozen=True)
class DeliveryDecision:
    payload:str
    before:int
    after:int
    accepted:bool
    reason:str

def choose(original, candidate, *, eligible, fidelity, features, enabled):
    if not isinstance(original,str):raise TypeError("Original wire payload must be text")
    before=estimate_text(original)
    def retain(reason):return DeliveryDecision(original,before,before,False,reason)
    if not enabled:return retain("policy_disabled")
    if not eligible:return retain("adapter_not_eligible")
    if not isinstance(candidate,str) or not candidate.strip() or not features:return retain("no_candidate")
    if fidelity!="passed":return retain("fidelity_not_passed")
    after=estimate_text(candidate)
    if after>=before or len(candidate.encode("utf-8"))>=len(original.encode("utf-8")):
        return retain("wire_not_smaller")
    return DeliveryDecision(candidate,before,after,True,"accepted_reducing_wire")

def discard(response, reason):
    """Keep the decision trace while removing claims about a rejected candidate."""
    r=response.report
    for d in r.decisions:
        if d.status=="executed":d.status="skipped";d.reason=reason
    r.executed_features=[];r.executed_feature=None;r.engine=None
    r.optimized_estimated_tokens=None;r.estimated_reduction_tokens=None;r.estimated_reduction_percent=None
    response.optimized_context=None
    return response
