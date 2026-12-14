"""Opt-in local Responses gateway preview, inspired by consolidated ATOF.

Separate operator-approved API credential, never reads Codex login files.
Stateful fresh tool outputs only; all stateless/full-history requests pass
unchanged. No automatic provider configuration, no redirects or retry.
"""
import asyncio
from collections import OrderedDict
import hashlib
import hmac
import json
import os
import re
import time
import uuid
import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import Response, StreamingResponse
from .models import OptimizeRequest, OptimizationReport, OptimizeResponse
from .service import optimize
from .legacy.tokens import estimate_text
from .native_runtime import _ERROR
from .delivery import policy_enabled

def enabled():
    return policy_enabled("codex")
from .universal_security import contains_sensitive
from .security_guard import INDIRECT
from .analytics import record, record_usage
from .delivery import choose

UPSTREAM="https://api.openai.com/v1"
LIMIT=2_000_000
MAX_TOKENS=50_000_000

def usage_counts(response):
    usage=response.get("usage")
    if not isinstance(usage,dict):return None
    a,b=usage.get("input_tokens"),usage.get("output_tokens")
    if any(type(x) is not int or not 0<=x<=MAX_TOKENS for x in (a,b)):return None
    details=usage.get("input_tokens_details")
    cached=details.get("cached_tokens") if isinstance(details,dict) else None
    if cached is not None and (type(cached) is not int or not 0<=cached<=a):return None
    return {"input_tokens":a,"output_tokens":b,"cache_read_tokens":cached,
            "cache_write_tokens":None,"model_calls":1,"verified_provider_savings":False}

class SSE:
    """Observe bounded terminal frames while relaying original decoded bytes."""
    def __init__(self):
        self.buffer=b"";self.completed=None;self.invalid=False
    def feed(self,chunk):
        if self.invalid:return
        self.buffer+=chunk
        if len(self.buffer)>LIMIT:
            self.invalid=True;self.buffer=b"";self.completed=None;return
        while (m:=re.search(rb"\r?\n\r?\n",self.buffer)):
            frame=self.buffer[:m.start()];self.buffer=self.buffer[m.end():]
            lines=[line[5:].lstrip() for line in frame.splitlines() if line.startswith(b"data:")]
            try:val=json.loads(b"\n".join(lines))
            except (ValueError,UnicodeError):continue
            if isinstance(val,dict) and val.get("type")=="response.completed" and isinstance(val.get("response"),dict):
                self.completed=val["response"]

def terminal_candidate(response,request_model):
    """Only completed provider response IDs and exact exec_command call IDs."""
    if not isinstance(response,dict) or response.get("status")!="completed":return None
    rid=response.get("id");out=response.get("output")
    if not isinstance(rid,str) or len(rid)>256 or not isinstance(out,list):return None
    calls=set()
    for item in out:
        if not isinstance(item,dict) or item.get("type")!="function_call" or item.get("name")!="exec_command":continue
        call=item.get("call_id")
        if isinstance(call,str) and 0<len(call)<=256:calls.add(call)
    return rid,(time.monotonic(),request_model,calls)

def create_app(*,gateway_token,upstream_key,approved_models,transport=None):
    if not isinstance(gateway_token,str) or len(gateway_token)<32 or not upstream_key or gateway_token==upstream_key or not approved_models:
        raise ValueError("Separate gateway token, approved API credential and model allowlist required")
    app=FastAPI(title="ATOF Codex gateway preview",docs_url=None,redoc_url=None,openapi_url=None)
    prior=OrderedDict();lock=asyncio.Lock()

    def authorize(req):
        host=req.url.hostname
        supplied=req.headers.get("authorization","")
        if host not in ("localhost","127.0.0.1","::1") or req.headers.get("origin") or not hmac.compare_digest(supplied,"Bearer "+gateway_token):
            raise HTTPException(403,"Approved loopback gateway token required")

    async def prepare(raw,data):
        if not enabled():return raw,None
        items=data.get("input")
        previous=data.get("previous_response_id")
        if not isinstance(previous,str) or not isinstance(items,list) or len(items)!=1:return raw,None
        item=items[0]
        if not isinstance(item,dict) or item.get("type")!="function_call_output":return raw,None
        call=item.get("call_id");value=item.get("output")
        if not isinstance(call,str) or not isinstance(value,str) or not 0<len(value)<=300000:return raw,None
        if contains_sensitive(value) or INDIRECT.search(value) or not _ERROR.search(value) or value.lstrip().startswith(("{","[")) or "<shellId:" in value or "Process exited with code" in value:return raw,None
        # Never rewrite historic or replayed items. Reserve known fresh call once.
        async with lock:
            found=prior.get(previous)
            if not found or time.monotonic()-found[0]>1800 or found[1]!=data.get("model") or call not in found[2]:return raw,None
            found[2].discard(call)
        report=optimize(OptimizeRequest(task="Analyze error diagnostics",agent="codex",error_output=value),
                transport="owned_adapter",source_kind="owned_adapter",record_metrics=False)
        reduced=report.optimized_context
        if not reduced or report.report.fidelity_status!="passed" or report.report.control_policy!="enabled":return raw,None
        after={**data,"input":[{**item,"output":reduced}]}
        candidate=json.dumps(after,ensure_ascii=False,separators=(",",":")).encode("utf-8")
        gate=choose(raw.decode("utf-8"),candidate.decode("utf-8"),eligible=True,fidelity=report.report.fidelity_status,
                    features=report.report.executed_features,enabled=enabled())
        if not gate.accepted:return raw,None
        return gate.payload.encode("utf-8"),report

    async def remember(response,request_model):
        value=terminal_candidate(response,request_model)
        if not value:return
        rid,entry=value
        async with lock:
            # Keep consumed provenance consumed even if a completed response is replayed.
            if rid not in prior:prior[rid]=entry
            while len(prior)>256:prior.popitem(last=False)

    def finish(report,raw,response,request_model):
        if report is None:
            report=OptimizeResponse(report=OptimizationReport(request_id=str(uuid.uuid4()),agent="codex",
                intent="gateway_passthrough",original_estimated_tokens=estimate_text(raw.decode("utf-8")),
                source_kind="owned_adapter",execution_transport="owned_adapter",delivery_status="observed_only"))
        r=report.report
        completed=isinstance(response,dict) and response.get("status")=="completed"
        if completed:r.delivery_status="owned_sender_returned"
        elif r.executed_features:r.delivery_status="owned_sender_failed"
        try:
            record(report)
            counts=usage_counts(response) if completed else None
            if counts:
                rid=response.get("id")
                if isinstance(rid,str) and rid:
                    ref=hashlib.sha256(rid.encode()).hexdigest()
                    model=response.get("model")
                    record_usage(ref,"codex_gateway_upstream",{**counts,"request_id":r.request_id,
                        "models":[model if isinstance(model,str) and len(model)<=128 else request_model],
                        "origin":"upstream_response_usage","provider_savings_verified":False})
        except (OSError,ValueError,RuntimeError,__import__("sqlite3").Error):pass

    async def upstream(req,endpoint):
        authorize(req)
        # Do not proxy arbitrary routes, queries, caller credentials or cookies.
        if req.url.query:raise HTTPException(400,"Query parameters unsupported by preview")
        raw=b"";data={};report=None
        if req.method=="POST":
            async for chunk in req.stream():
                raw+=chunk
                if len(raw)>LIMIT:raise HTTPException(413,"Request too large")
            try:data=json.loads(raw)
            except (ValueError,UnicodeError):raise HTTPException(400,"Invalid JSON") from None
            if not isinstance(data,dict) or not isinstance(data.get("model"),str) or data["model"] not in approved_models:
                raise HTTPException(403,"Model not approved")
        outgoing=raw
        if endpoint=="responses":outgoing,report=await prepare(raw,data)
        if report is not None and not enabled():outgoing,report=raw,None
        client=httpx.AsyncClient(transport=transport,follow_redirects=False,trust_env=False,timeout=httpx.Timeout(300,connect=10))
        try:
            request=client.build_request(req.method,UPSTREAM+"/"+endpoint,
                headers={"Authorization":"Bearer "+upstream_key,"Content-Type":"application/json","Accept":"text/event-stream, application/json"},
                content=outgoing if req.method=="POST" else None)
            response=await client.send(request,stream=True)
        except httpx.HTTPError:
            await client.aclose()
            if endpoint=="responses":finish(report,raw,None,data.get("model"))
            raise HTTPException(502,"Approved upstream unavailable; no retry") from None
        content_type=response.headers.get("content-type","application/json")
        if endpoint=="responses" and response.is_success and "text/event-stream" in content_type:
            async def stream():
                parser=SSE()
                complete=None
                try:
                    async for chunk in response.aiter_bytes():
                        parser.feed(chunk);yield chunk
                    complete=parser.completed
                    if complete:await remember(complete,data["model"])
                finally:
                    await response.aclose();await client.aclose()
                    finish(report,raw,complete,data["model"])
            return StreamingResponse(stream(),status_code=response.status_code,media_type="text/event-stream")
        try:
            body=await response.aread()
            if endpoint=="responses":
                try:value=json.loads(body) if response.is_success else None
                except (ValueError,UnicodeError):value=None
                if isinstance(value,dict):await remember(value,data["model"])
                finish(report,raw,value,data["model"])
            return Response(body,status_code=response.status_code,media_type=content_type)
        finally:await response.aclose();await client.aclose()

    @app.get("/v1/models")
    async def models(req:Request):return await upstream(req,"models")
    @app.post("/v1/responses")
    async def responses(req:Request):return await upstream(req,"responses")
    @app.post("/v1/responses/compact")
    async def compact(req:Request):return await upstream(req,"responses/compact")
    return app

def main():
    import uvicorn
    models={x.strip() for x in os.environ.get("ATOF_CODEX_APPROVED_MODELS","").split(",") if x.strip()}
    mode=os.environ.get('ATOF_CODEX_AUTH_MODE','api_key')
    if mode=='api_key':credential=os.environ.get('ATOF_CODEX_UPSTREAM_API_KEY','')
    elif mode=='chatgpt_plan_oauth':credential=os.environ.get('ATOF_CODEX_APPROVED_OAUTH_ACCESS_TOKEN','')
    else:raise ValueError('Unsupported authentication mode')
    # The caller must obtain its own authorized OAuth token through registered Sign in with ChatGPT.
    # No automatic discovery, native login token reuse, refresh, or private backend access.
    app=create_app(gateway_token=os.environ.get("ATOF_CODEX_GATEWAY_TOKEN",""),
                   upstream_key=credential,approved_models=models)
    uvicorn.run(app,host="127.0.0.1",port=8769,access_log=False)

if __name__=="__main__":main()
