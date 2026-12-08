"""Restricted remote candidate-only API. Never mounts local MCP or dashboard.

Single shared pilot credential; private Azure ingress and organizational
authorization required. No model dispatch, source path reads, or stored input.
"""
import hashlib
import hmac
import json
import os
import re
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
from .security_guard import INDIRECT, unique_json_pairs
from .registry import FeatureRegistry

MAX_BODY = 262144
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


class CandidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task: str = Field(min_length=1, max_length=20000)
    context: str = Field(min_length=1, max_length=200000)
    context_type: Literal["context", "error_output", "test_output", "diff", "tool_output"]
    ide: Literal["vscode", "intellij", "api"]
    authorized: StrictBool
    optimization_enabled: StrictBool = True


def candidate(value):
    if not value.authorized:
        return 403, {"detail": "Explicit evidence authorization required"}
    if any(contains_sensitive(x) or INDIRECT.search(x) for x in (value.task, value.context)):
        return 422, {"detail": "Sensitive or untrusted evidence rejected"}
    req = OptimizeRequest(task=value.task, **{value.context_type: value.context},
                          optimization_enabled=value.optimization_enabled)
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
        "request_id": report.request_id, "status": "candidate_prepared" if gate.accepted else "original_retained",
        "measurement_level": 1, "measurement_method": "local_heuristic_estimate",
        "original_estimated_tokens": gate.before, "optimized_estimated_tokens": gate.after,
        "estimated_tokens_saved": gate.before-gate.after,
        "estimated_reduction_percent": round(100*(gate.before-gate.after)/gate.before, 2) if gate.before else 0,
        "executed_features": report.executed_features if gate.accepted else [],
        "fidelity_status": report.fidelity_status,
        "reason": gate.reason, "latency_ms": round((time.perf_counter()-start)*1000, 3),
        "optimized_context": gate.payload if gate.accepted else None,
        "delivery_status": "candidate_prepared" if gate.accepted else "not_attempted",
        "model_consumption_verified": False, "provider_savings_verified": False,
        "actual_provider_tokens_saved": None,
    }


def create_app(token=None):
    token = token if token is not None else os.environ.get("ATOF_CLOUD_API_TOKEN")
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        raise ValueError("Private 43-character cloud pilot credential required")
    expected = hashlib.sha256(token.encode()).digest()
    app = FastAPI(title="ATOF Cloud Candidate API", docs_url=None, redoc_url=None, openapi_url=None)
    slots = asyncio.Semaphore(8)

    def response(data, status=200):
        return JSONResponse(data, status_code=status, headers={"Cache-Control": "no-store"})

    @app.middleware("http")
    async def boundary(request, call_next):
        if request.url.path != "/health":
            header = request.headers.get("authorization", "")
            supplied = header[7:] if header.startswith("Bearer ") else ""
            if (not TOKEN.fullmatch(supplied)
                    or not hmac.compare_digest(hashlib.sha256(supplied.encode()).digest(), expected)):
                return response({"detail": "Unauthorized"}, 401)
            if request.headers.get("origin"):
                return response({"detail": "Browser cross-origin requests denied"}, 403)
        return await call_next(request)

    @app.get("/health")
    def health():
        return response({"status": "ok", "scope": "cloud_candidate_only"})

    @app.get("/v1/features")
    def features():
        return response({"count": len(FeatureRegistry().all()),
                         "features": [{"id": f.id, "name": f.name} for f in FeatureRegistry().all()],
                         "provider_savings_verified": False})

    @app.post("/v1/cloud/optimize")
    async def process(request: Request):
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return response({"detail": "JSON required"}, 415)
        if slots.locked():
            return response({"detail": "Capacity reached"}, 429)
        async with slots:
            async def read():
                raw = bytearray()
                async for chunk in request.stream():
                    raw.extend(chunk)
                    if len(raw) > MAX_BODY:
                        raise OverflowError()
                return bytes(raw)
            try:
                raw = await asyncio.wait_for(read(), timeout=10)
                data = CandidateRequest.model_validate(json.loads(raw, object_pairs_hook=unique_json_pairs))
            except OverflowError:
                return response({"detail": "Request too large"}, 413)
            except asyncio.TimeoutError:
                return response({"detail": "Request timed out"}, 408)
            except (ValueError, ValidationError, RecursionError):
                return response({"detail": "Invalid candidate request"}, 422)
            try:
                status, result = await run_in_threadpool(candidate, data)
            except Exception:
                return response({"detail": "Optimization unavailable; retain original"}, 503)
            return response(result, status)
    return app
