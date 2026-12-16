"""Application adapter for new/existing AI applications (SDK + REST prepare).

Only caller-authorized typed evidence, no repository crawling or native chat
interception. SDK owns one approved sender per identity and model. REST prepare
does not submit paid requests or accept credentials. Runtime effects are kept
separate from input reduction metrics.
"""
from dataclasses import dataclass
from threading import RLock
from time import perf_counter
from typing import Callable
from uuid import uuid4
import sqlite3
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator
from .models import OptimizeRequest, OptimizeResponse, OptimizationReport, FeatureDecision
from .orchestrator import compose, source_sections
from .service import optimize
from .structured import StructuredRequest, Unit, optimize_structured
from .review_runtime import compact_facts, canonical, digest, OwnedRuntime
from .delivery import finalize, policy_enabled, discard
from .legacy.tokens import estimate_text
from .analytics import record, record_application_effects

class Fact(BaseModel):
    model_config=ConfigDict(extra="forbid")
    subject:str=Field(min_length=1,max_length=2000)
    predicate:str=Field(min_length=1,max_length=2000)
    object:str=Field(min_length=1,max_length=2000)

class ApplicationRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    task:str=Field(min_length=1,max_length=20000)
    evidence:OptimizeRequest|None=None
    retrieval:list[Unit]=Field(default_factory=list,max_length=128)
    facts:list[Fact]=Field(default_factory=list,max_length=128)
    prefix:str=Field(default="",max_length=100000)
    top_k:int=Field(default=3,ge=1,le=128)
    authorized:StrictBool=False
    enabled:StrictBool=True
    cacheable:StrictBool=False
    revision:str|None=Field(default=None,max_length=128)
    prompt_cache:StrictBool=False
    required_terms:list[str]=Field(default_factory=list,max_length=32)
    baseline_output_cap:int=Field(default=256,ge=16,le=4096)
    output_cap:int|None=Field(default=None,ge=16,le=4096)

    @model_validator(mode="after")
    def valid(self):
        if not self.task.strip():raise ValueError("Task required")
        if sum(bool(x) for x in (self.evidence,self.retrieval,self.facts))>1:
            raise ValueError("Select one explicit evidence contract")
        if self.evidence and (self.evidence.task!=self.task or self.evidence.feature_override is not None
                             or self.evidence.agent!="custom_api" or not self.evidence.execute
                             or self.evidence.delivery_mode!="return_payload"):
            raise ValueError("Evidence request must match task and use default execution")
        if self.output_cap is not None and self.output_cap>self.baseline_output_cap:
            raise ValueError("Output cap must not exceed baseline")
        if any(not t.strip() or len(t)>128 for t in self.required_terms):
            raise ValueError("Invalid quality terms")
        if self.cacheable and (not self.revision or not self.required_terms):
            raise ValueError("Cache requires explicit stable revision and quality terms")
        if self.output_cap is not None and not self.required_terms:
            raise ValueError("Reduced output budget requires quality terms")
        if len(self.prefix)+len(self.task)+len(canonical(self.model_dump(mode="json",exclude={"prefix","task"})))>280000:
            raise ValueError("Application input exceeds bound")
        return self

def wire(task,evidence,prefix):
    # Same framing as OwnedRuntime; protected prefix and exact task unchanged.
    return prefix+"\n\nTask:\n"+task+"\n\nEvidence:\n"+evidence

@dataclass
class Prepared:
    request:ApplicationRequest
    original:str
    evidence:str
    result:OptimizeResponse
    before:int
    after:int
    reason:str
    def public(self):
        return {"request_id":self.result.report.request_id,
                "prompt":wire(self.request.task,self.evidence,self.request.prefix),
                "original_estimated_tokens":self.before,"optimized_estimated_tokens":self.after,
                "estimated_reduction_tokens":self.before-self.after,
                "reason":self.reason,"report":self.result.report.model_dump(mode="json"),
                "delivery":"caller_must_submit","model_consumption_verified":False,
                "provider_savings_verified":False}

def prepare(request:ApplicationRequest, *, persist=True):
    if request.authorized is not True:raise PermissionError("Application evidence authorization required")
    started=perf_counter()
    active=request.enabled and policy_enabled()
    if request.evidence:
        original=compose(source_sections(request.evidence))
        result=optimize(request.evidence.model_copy(update={"optimization_enabled":active and request.evidence.optimization_enabled}),
                        transport="owned_adapter",source_kind="owned_adapter",record_metrics=False)
        candidate=result.optimized_context
    elif request.retrieval:
        items=[x.model_dump() for x in request.retrieval]
        original=canonical([{"id":x["id"],"text":x["text"]} for x in items])
        structured=optimize_structured(StructuredRequest(task=request.task,kind="retrieval",items=items,
                    authorized=True,allow_pruning=True,top_k=request.top_k,optimization_enabled=active),persist=False)
        result=OptimizeResponse(report=OptimizationReport.model_validate(structured["report"]))
        candidate=canonical([{"id":x["id"],"text":x["text"]} for x in structured["items"]]) if result.report.executed_features else None
    elif request.facts:
        facts=[x.model_dump() for x in request.facts]
        original=canonical(facts)
        compact=compact_facts(facts,enabled=active)
        result=OptimizeResponse(report=OptimizationReport(request_id=str(uuid4()),intent="typed_fact_compression",
            agent="custom_api",original_estimated_tokens=compact["before"],control_policy="enabled" if active else "request_disabled"))
        candidate=compact["prepared"] if compact["applied"] else None
        if candidate:
            result.report.decisions=[FeatureDecision(feature_id="core.semantic_compression",status="executed",
                reason="typed_facts_round_trip_verified",estimated_before=compact["before"],estimated_after=compact["after"])]
            result.report.executed_features=["core.semantic_compression"];result.report.executed_feature="core.semantic_compression"
            result.report.engine="TypedFactCompactor";result.report.fidelity_status="passed"
    else:
        original="";candidate=None
        result=optimize(OptimizeRequest(task=request.task,optimization_enabled=active),
                        transport="owned_adapter",source_kind="owned_adapter",record_metrics=False)
    r=result.report
    gate=finalize(result,wire(request.task,original,request.prefix),
                  wire(request.task,candidate,request.prefix) if candidate is not None else None,
                  eligible=True,enabled=active and policy_enabled(),
                  accepted_status="owned_payload_prepared",rejected_status="owned_payload_prepared",
                  retained_context=candidate)
    r.execution_transport="owned_adapter";r.source_kind="owned_adapter"
    r.execution_duration_ms=round((perf_counter()-started)*1000,3)
    if not gate.accepted and not active:
        r.control_policy="request_disabled" if not request.enabled else "disabled"
    prepared=Prepared(request,original,candidate if gate.accepted else original,result,gate.before,gate.after,gate.reason)
    if persist:_safe_record(result,{"status":"caller_must_submit","runtime_features":[],
        "prepared_wire_before":gate.before,"prepared_wire_after":gate.after})
    return prepared

def _safe_record(response,effects=None):
    try:
        record(response)
        if effects is not None:record_application_effects(response.report.request_id,effects)
    except (OSError,ValueError,RuntimeError,sqlite3.Error):pass

class ApplicationRuntime:
    """Explicit single-identity SDK. Sender receives the actual Responses body.
    
    Provider-specific support for prompt_cache_key / max_output_tokens must be
    configured by the owner. Never shares cache across identity/model instances.
    """
    def __init__(self,sender:Callable,model:str,scope:str,*,supports_prompt_cache=False,supports_output_cap=False):
        if not callable(sender):raise ValueError("Approved sender required")
        self.runtime=OwnedRuntime(sender,model,scope)
        self.model=model
        self.supports_prompt_cache=supports_prompt_cache is True
        self.supports_output_cap=supports_output_cap is True
        self.lock=RLock()

    def invalidate_cache(self):
        """Call when application authorization or evidence scope changes."""
        with self.lock:
            self.runtime.invalidate_cache()

    def dispatch(self,request:ApplicationRequest,*,authorized=False,persist=True):
        if authorized is not True or request.authorized is not True:raise PermissionError("Explicit dispatch consent required")
        with self.lock:
            return self._dispatch(request,persist)

    @staticmethod
    def _sensitive_original(request,prepared):
        from .universal_security import contains_sensitive
        return any(contains_sensitive(x) for x in (request.task,request.prefix,prepared.original))

    def _dispatch(self,request,persist):
        started=perf_counter()
        prepared=prepare(request,persist=False)
        if not policy_enabled():
            prepared=prepare(request.model_copy(update={"enabled":False}),persist=False)
        result=prepared.result;r=result.report
        active=request.enabled and policy_enabled()
        evidence=prepared.evidence
        if not active and prepared.after<prepared.before:
            discard(result,"policy_disabled_before_dispatch");r.control_policy="disabled"
            prepared=Prepared(request,prepared.original,prepared.original,result,prepared.before,prepared.before,"policy_disabled")
            evidence=prepared.original
        try:
            outcome=self.runtime.ask(request.task,evidence,prefix=request.prefix,required=tuple(request.required_terms),
                enabled=active,cacheable=request.cacheable and not self._sensitive_original(request,prepared),revision=request.revision,
                prompt_cache=request.prompt_cache and self.supports_prompt_cache and not self._sensitive_original(request,prepared),
                output_cap=request.output_cap if self.supports_output_cap else None,
                baseline_cap=request.baseline_output_cap,
                original_identity=digest([request.task,prepared.original,request.prefix]))
        except Exception:
            discard(result,"sender_failed")
            r.delivery_status="owned_sender_failed"
            effects={"model":self.model,"status":"submission_unconfirmed","runtime_features":[],"model_calls":None,
                     "input_tokens":None,"output_tokens":None,"cached_input_tokens":None,
                     "quality_passed":False,"latency_ms":round((perf_counter()-started)*1000,3)}
            if persist:_safe_record(result,effects)
            return {"answer":None,"report":r.model_dump(mode="json"),"runtime":effects,"provider_savings_verified":False}
        # A cache hit did not submit the prepared payload on this request.
        if outcome["cache_hit"]:
            discard(result,"response_cache_hit_no_model_submission")
            r.delivery_status="not_attempted"
        else:r.delivery_status="owned_sender_returned"
        effects={k:v for k,v in outcome.items() if k not in ("answer","features","provider_savings_verified")}
        effects.update(model=self.model,status="response_cache_hit" if outcome["cache_hit"] else "sender_returned",
                       runtime_features=outcome["features"],latency_ms=round((perf_counter()-started)*1000,3),
                       prepared_wire_before=prepared.before,prepared_wire_after=prepared.after)
        if persist:_safe_record(result,effects)
        return {"answer":outcome["answer"],"report":r.model_dump(mode="json"),"runtime":effects,
                "provider_savings_verified":False,"model_consumption_verified":False}
