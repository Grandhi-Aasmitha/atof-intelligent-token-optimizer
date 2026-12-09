"""Phase 14 restricted reusable API, separate from local MCP and dashboard.

Private HTTPS ingress required. No model dispatch, filesystem evidence reads
or stored inputs. Legacy pilot token or scoped, expiring client digests.
"""
import json
import os
import time
import asyncio
from typing import Literal
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError
from starlette.concurrency import run_in_threadpool
from .models import OptimizeRequest
from .service import optimize
from .delivery import finalize, policy_enabled, discard
from .orchestrator import compose, source_sections
from .universal_security import contains_sensitive
from .security_guard import INDIRECT, unique_json_pairs, RequestBudget
from .cloud_security import credentials, authenticate, Receipts
from .control import snapshot
from .detection import detect
from .readiness import readiness
from .registry import FeatureRegistry

MAX_BODY = 262144
API_VERSION = "atof-cloud/1"


class CandidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task: str = Field(min_length=1, max_length=20000)
    context: str = Field(min_length=1, max_length=200000)
    context_type: Literal["context", "error_output", "test_output", "diff", "tool_output"]
    ide: Literal["vscode", "intellij", "api"]
    authorized: StrictBool
    optimization_enabled: StrictBool = True
    record_metadata: StrictBool = False


def _input(value):
    return OptimizeRequest(task=value.task, **{value.context_type: value.context},
                           optimization_enabled=value.optimization_enabled)


def _validate_evidence(value):
    if not value.authorized:
        return 403, {"detail": "Explicit evidence authorization required"}
    if any(contains_sensitive(x) or INDIRECT.search(x) for x in (value.task, value.context)):
        return 422, {"detail": "Sensitive or untrusted evidence rejected"}
    return None


def candidate(value):
    rejected = _validate_evidence(value)
    if rejected:
        return rejected
    req = _input(value)
    original = compose(source_sections(req))
    start = time.perf_counter()
    result = optimize(req, record_metrics=False)
    gate = finalize(result, original, result.optimized_context,
                    eligible=True, enabled=policy_enabled(),
                    accepted_status="owned_payload_prepared", rejected_status="not_attempted")
    if gate.accepted and (contains_sensitive(gate.payload) or INDIRECT.search(gate.payload)):
        discard(result, "unsafe_candidate")
        return 422, {"detail": "Unsafe candidate rejected"}
    report = result.report
    return 200, {
        "api_version": API_VERSION, "request_id": report.request_id, "status": "candidate_prepared" if gate.accepted else "original_retained",
        "measurement_level": 1, "measurement_method": "local_heuristic_estimate",
        "original_estimated_tokens": gate.before, "optimized_estimated_tokens": gate.after,
        "estimated_tokens_saved": gate.before-gate.after,
        "estimated_reduction_percent": round(100*(gate.before-gate.after)/gate.before, 2) if gate.before else 0,
        "executed_features": report.executed_features if gate.accepted else [],
        "selected_features": report.selection_policy.get("selected_features", []),
        "control_policy": report.control_policy,
        "comparison_boundary": "supplied_evidence_only",
        "fidelity_status": report.fidelity_status,
        "reason": gate.reason, "latency_ms": round((time.perf_counter()-start)*1000, 3),
        "optimized_context": gate.payload if gate.accepted else None,
        "delivery_status": "candidate_prepared" if gate.accepted else "not_attempted",
        "model_consumption_verified": False, "provider_savings_verified": False,
        "actual_provider_tokens_saved": None,
    }


def create_app(token=None, *, client_config=None, per_minute=120, concurrency=8):
    if token is None and client_config is None:
        token = os.environ.get("ATOF_CLOUD_API_TOKEN")
        client_config = os.environ.get("ATOF_CLOUD_CLIENTS_JSON")
    principals = credentials(token,client_config)
    app = FastAPI(title="ATOF Cloud Candidate API", docs_url=None, redoc_url=None, openapi_url=None)
    budget = RequestBudget(per_minute=per_minute,concurrency=concurrency)
    receipts = Receipts()

    def response(data, status=200):
        return JSONResponse(data, status_code=status,
                            headers={"Cache-Control":"no-store","X-ATOF-API-Version":API_VERSION})

    @app.middleware("http")
    async def boundary(request, call_next):
        # Only probes are unauthenticated. Platform ingress must enforce TLS
        # and network/rate boundaries; forwarded headers are not trusted.
        if request.url.path in ("/health","/ready") and request.method=="GET":
            return await call_next(request)
        principal=authenticate(principals,request.headers.get("authorization"))
        if principal is None:
            return response({"detail":"Unauthorized"},401)
        if request.headers.get("origin"):
            return response({"detail":"Browser cross-origin requests denied"},403)
        request.state.principal=principal
        reason=budget.acquire(principal.id)
        if reason:
            return response({"detail":reason},429)
        try:
            return await call_next(request)
        finally:
            budget.release()

    def scope(request, required):
        return required in request.state.principal.scopes

    @app.get("/health")
    def health():
        return response({"status":"ok","scope":"cloud_candidate_only","api_version":API_VERSION})

    @app.get("/ready")
    def ready():
        available=snapshot()["available"] and len(FeatureRegistry().all())==48
        return response({"status":"ready" if available else "unavailable"},200 if available else 503)

    @app.get("/v1/features")
    def features(request:Request):
        if not scope(request,"read"):
            return response({"detail":"Scope denied"},403)
        inventory=readiness()
        return response({"count":inventory["total"],"features":inventory["features"],
                         "provider_savings_verified":False})

    @app.get("/v1/cloud/capabilities")
    def capabilities(request:Request):
        if not scope(request,"read"):
            return response({"detail":"Scope denied"},403)
        return response({"api_version":API_VERSION,"request_schema":CandidateRequest.model_json_schema(),
                         "scopes":sorted(request.state.principal.scopes),
                         "max_request_bytes":MAX_BODY,"measurement_level":1,
                         "supported":["detect","optimize","compare","policy","optional_adapter_receipt"],
                         "unsupported":["remote_workspace_read","remote_mcp","model_dispatch","provider_usage",
                                        "durable_analytics","tenant_isolation","structured_input"],
                         "provider_savings_verified":False})

    @app.get("/v1/policy")
    def policy(request:Request):
        if not scope(request,"read"):
            return response({"detail":"Scope denied"},403)
        state=snapshot()
        return response({"available":state["available"],"enabled":state["settings"]["enabled"],
                         "scope":"service_instance_policy"},200 if state["available"] else 503)

    async def read_json(request, limit=MAX_BODY):
        if request.headers.get("content-type","").split(";")[0].strip().lower()!="application/json":
            return None,response({"detail":"JSON required"},415)
        async def read():
            raw=bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw)>limit:
                    raise OverflowError()
            return bytes(raw)
        try:
            raw=await asyncio.wait_for(read(),timeout=10)
            return json.loads(raw,object_pairs_hook=unique_json_pairs),None
        except OverflowError:
            return None,response({"detail":"Request too large"},413)
        except asyncio.TimeoutError:
            return None,response({"detail":"Request timed out"},408)
        except (ValueError,RecursionError):
            return None,response({"detail":"Invalid JSON"},422)

    async def parse(request, required):
        if not scope(request,required):
            return None,response({"detail":"Scope denied"},403)
        raw,error=await read_json(request)
        if error is not None:
            return None,error
        try:
            value=CandidateRequest.model_validate(raw)
        except ValidationError:
            return None,response({"detail":"Invalid candidate request"},422)
        rejected=_validate_evidence(value)
        if rejected:
            return None,response(rejected[1],rejected[0])
        if value.record_metadata and not scope(request,"receipt"):
            return None,response({"detail":"Receipt scope required"},403)
        return value,None

    @app.post("/v1/cloud/optimize")
    @app.post("/v1/optimize")
    async def process(request:Request):
        value,error=await parse(request,"optimize")
        if error is not None:
            return error
        try:
            status,result=await run_in_threadpool(candidate,value)
            if status==200 and result["status"]=="candidate_prepared" and value.record_metadata:
                receipts.add(request.state.principal,result)
                result["receipt_available"]=True
            elif status==200:
                result["receipt_available"]=False
            return response(result,status)
        except Exception:
            return response({"detail":"Optimization unavailable; retain original"},503)

    @app.post("/v1/cloud/detect")
    @app.post("/v1/detect")
    async def detection(request:Request):
        value,error=await parse(request,"read")
        if error is not None:
            return error
        try:
            result=await run_in_threadpool(detect,_input(value))
            return response({"api_version":API_VERSION,"selected_features":result["selected_features"],
                             "control_policy":result["control_policy"],"executed":False,
                             "provider_savings_verified":False})
        except Exception:
            return response({"detail":"Detection unavailable"},503)

    @app.post("/v1/cloud/compare")
    @app.post("/v1/compare")
    async def comparison(request:Request):
        value,error=await parse(request,"compare")
        if error is not None:
            return error
        def paired():
            a_status,a=candidate(value.model_copy(update={"optimization_enabled":False,"record_metadata":False}))
            b_status,b=candidate(value.model_copy(update={"optimization_enabled":True,"record_metadata":False}))
            if a_status!=200 or b_status!=200:
                return max(a_status,b_status),{"detail":"Comparison rejected"}
            # No diagnostic bypass. Both arms obey service policy.
            keys=("status","original_estimated_tokens","optimized_estimated_tokens","executed_features",
                  "fidelity_status","control_policy","latency_ms")
            return 200,{"api_version":API_VERSION,"off":{k:a[k] for k in keys},"on":{k:b[k] for k in keys},
                        "estimated_tokens_saved":a["optimized_estimated_tokens"]-b["optimized_estimated_tokens"],
                        "measurement_level":1,"measurement_method":"local_heuristic_estimate",
                        "comparison_boundary":"supplied_evidence_only","model_calls":0,
                        "model_consumption_verified":False,"provider_savings_verified":False,
                        "actual_provider_tokens_saved":None}
        try:
            status,result=await run_in_threadpool(paired)
            return response(result,status)
        except Exception:
            return response({"detail":"Comparison unavailable"},503)

    @app.post("/v1/delivery/ack")
    async def ack(request:Request):
        if not scope(request,"receipt"):
            return response({"detail":"Scope denied"},403)
        raw,error=await read_json(request,4096)
        if error is not None:
            return error
        if not isinstance(raw,dict) or set(raw)!={"request_id","outcome"} or raw["outcome"]!="adapter_output_emitted":
            return response({"detail":"Invalid receipt"},422)
        if not receipts.acknowledge(request.state.principal,raw["request_id"]):
            return response({"detail":"Receipt unavailable"},404)
        return response({"recorded":True,"delivery_stage":"adapter_reported_emission",
                         "model_consumption_verified":False,"provider_savings_verified":False})

    @app.get("/v1/analytics/summary")
    def analytics(request:Request):
        if not scope(request,"receipt"):
            return response({"detail":"Scope denied"},403)
        return response(receipts.summary(request.state.principal))

    return app
