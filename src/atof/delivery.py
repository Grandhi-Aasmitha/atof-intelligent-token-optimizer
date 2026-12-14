"""Shared final delivery guard for authorized, model-facing payloads.

The adapter owns envelope construction and the engine owns fidelity checks.
A positive local estimate alone never proves that a host accepted the payload.
"""
from dataclasses import dataclass
from .control import snapshot
from .legacy.tokens import estimate_text

def policy_enabled(agent=None):
    s=snapshot()
    return (s["available"] and s["settings"]["enabled"] and
            (agent not in ("copilot","codex","claude") or s["agent_states"][agent]["effective_enabled"]))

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


def finalize(response, original, candidate, *, eligible, enabled,
             accepted_status, rejected_status, retained_context=None,
             rejection_reason=None):
    """Apply one final wire gate and one reporting contract.

    The adapter builds the wire payload and chooses its delivery label. Some
    adapters retain only the evidence in optimized_context, not the envelope;
    retained_context is that explicit evidence representation. The shared gate
    measures the actual compared strings, never estimates from a prior stage.
    This method neither authorizes evidence nor submits anything to a model.
    """
    r = response.report
    gate = choose(original, candidate, eligible=eligible,
                  fidelity=r.fidelity_status, features=r.executed_features,
                  enabled=enabled and r.control_policy == "enabled")
    r.original_estimated_tokens = gate.before
    if gate.accepted:
        response.optimized_context = gate.payload if retained_context is None else retained_context
        r.optimized_estimated_tokens = gate.after
        r.estimated_reduction_tokens = gate.before - gate.after
        r.estimated_reduction_percent = round(100 * (gate.before - gate.after) / gate.before, 2)
        r.delivery_status = accepted_status
    else:
        discard(response, rejection_reason or gate.reason)
        r.delivery_status = rejected_status
    # The budget refers to the same final comparison boundary as the report.
    if r.token_budget is not None:
        r.budget_status = "within_budget" if gate.after <= r.token_budget else "over_budget"
    return gate
