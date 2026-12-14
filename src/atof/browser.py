"""Opt-in browser-owned single-turn requests. No native web chat access."""
import json
import os
import re
from dataclasses import dataclass, field
from typing import Literal
from urllib.request import Request, HTTPRedirectHandler, build_opener
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from .adapters import AgentAdapter
from .models import OptimizeRequest

Provider = Literal["openai", "gemini"]
CONFIG = {
    "openai": ("OPENAI_API_KEY", "ATOF_BROWSER_OPENAI_MODEL", "browser_openai"),
    "gemini": ("GEMINI_API_KEY", "ATOF_BROWSER_GEMINI_MODEL", "browser_gemini"),
}
MODEL_PATTERN = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}\Z")


class BrowserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Provider
    task: str = Field(min_length=1, max_length=20000)
    evidence: str = Field(default="", max_length=300000)
    consent: StrictBool

    def optimization_request(self):
        text = self.evidence
        slot = "context"
        if re.search(r"^diff --git ", text, re.M) and re.search(r"^@@ ", text, re.M):
            slot = "diff"
        elif re.search(r"\b(?:PASSED|FAILED)\b", text) and re.search(r"^\s*(?:test_|Tests run:)", text, re.M):
            slot = "test_output"
        elif re.search(r"Traceback \(most recent call last\)|^\s*[\w.]+(?:Error|Exception):", text, re.M):
            slot = "error_output"
        return OptimizeRequest(task=self.task, **({slot: text} if text else {}))


@dataclass(frozen=True)
class ApprovedProvider:
    provider: str
    model: str
    adapter_id: str
    key: str = field(repr=False)


def configured(provider):
    if os.getenv("ATOF_BROWSER_API_ENABLED") != "1" or provider not in CONFIG:
        return None
    key_name, model_name, adapter = CONFIG[provider]
    model, key = os.getenv(model_name, ""), os.getenv(key_name, "")
    if not key.strip() or not MODEL_PATTERN.fullmatch(model) or ".." in model:
        return None
    return ApprovedProvider(provider, model, adapter, key)


def status():
    providers = []
    for provider in CONFIG:
        item = configured(provider)
        if item:
            providers.append({"provider":item.provider, "model":item.model})
    return {"enabled":os.getenv("ATOF_BROWSER_API_ENABLED")=="1",
            "providers":providers, "native_web_chat_connected":False,
            "provider_savings_verified":False}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def provider_request(item, prompt):
    if item.provider == "openai":
        return ("https://api.openai.com/v1/responses",
                {"model":item.model,"input":prompt,"store":False,"max_output_tokens":2048},
                {"Authorization":"Bearer "+item.key})
    if item.provider == "gemini":
        return ("https://generativelanguage.googleapis.com/v1beta/models/"+item.model+":generateContent",
                {"contents":[{"role":"user","parts":[{"text":prompt}]}],
                 "generationConfig":{"maxOutputTokens":2048}},
                {"x-goog-api-key":item.key})
    raise ValueError("Unsupported provider")


def _post(url, body, headers):
    """Fixed provider destination, no redirect and no application retry."""
    req = Request(url, data=json.dumps(body).encode("utf-8"),
                  headers={"Content-Type":"application/json",**headers}, method="POST")
    with build_opener(NoRedirect()).open(req, timeout=60) as response:
        if response.status != 200:
            raise RuntimeError("Unexpected provider response")
        raw = response.read(4_000_001)
    if len(raw)>4_000_000:
        raise RuntimeError("Provider response exceeds limit")
    return json.loads(raw)


def extract_answer(provider, result):
    if provider == "openai":
        if result.get("status") != "completed":
            raise RuntimeError("Incomplete response")
        answer = "\n".join(c.get("text","") for item in result.get("output",[])
                           if item.get("type")=="message"
                           for c in item.get("content",[]) if c.get("type")=="output_text")
    else:
        candidate = result["candidates"][0]
        if candidate.get("finishReason") != "STOP":
            raise RuntimeError("Incomplete response")
        answer = "\n".join(p["text"] for p in candidate["content"]["parts"]
                           if "text" in p and not p.get("thought",False))
    if not answer.strip() or len(answer)>2_000_000:
        raise RuntimeError("Invalid text response")
    return answer


def usage_counts(provider,result):
    """Provider-reported fields only. Missing is unknown, never zero."""
    def count(value):
        return value if type(value) is int and 0<=value<=50_000_000 else None
    if provider=="openai":
        u=result.get("usage")
        if not isinstance(u,dict):u={}
        details=u.get("input_tokens_details")
        details=details if isinstance(details,dict) else {}
        incoming=count(u.get("input_tokens"))
        outgoing=count(u.get("output_tokens"))
        cache=count(details.get("cached_tokens"))
        total=count(u.get("total_tokens"))
        thinking=u.get("output_tokens_details")
        reasoning=count(thinking.get("reasoning_tokens")) if isinstance(thinking,dict) else None
        candidates=None
    elif provider=="gemini":
        u=result.get("usageMetadata")
        if not isinstance(u,dict):u={}
        incoming=count(u.get("promptTokenCount"))
        candidates=count(u.get("candidatesTokenCount"))
        reasoning=count(u.get("thoughtsTokenCount"))
        # Report the raw candidate count separately; never infer zero thoughts.
        outgoing=candidates+reasoning if candidates is not None and reasoning is not None else None
        cache=count(u.get("cachedContentTokenCount"))
        total=count(u.get("totalTokenCount"))
    else:raise ValueError("Unsupported provider")
    if cache is not None and (incoming is None or cache>incoming):cache=None
    if total is not None and incoming is not None and outgoing is not None and total<incoming+outgoing:total=None
    actual_model=result.get("model" if provider=="openai" else "modelVersion")
    if not isinstance(actual_model,str) or not MODEL_PATTERN.fullmatch(actual_model):actual_model=None
    return {"source":provider+"_response_usage","actual_model":actual_model,
            "input_tokens":incoming,"output_tokens":outgoing,
            "candidate_output_tokens":candidates,"reasoning_tokens":reasoning,
            "cache_read_tokens":cache,"total_tokens":total,
            "model_calls":1,"provider_savings_verified":False}


def preview():
    """Synthetic, local-only comparison using the same browser-owned adapter."""
    req=BrowserRequest(provider="openai",task="Could you please explain why the application reports this failure and identify the exception and retry limit without modifying any files.",
                       evidence="heartbeat ok\n"*150+"RuntimeError: database unavailable; retry limit=3",consent=False).optimization_request()
    adapter=AgentAdapter("browser_openai")
    off=adapter.prepare(req.model_copy(update={"optimization_enabled":False}),persist=False)
    current=adapter.prepare(req,persist=False)
    r=current.response.report
    return {"schema":"atof-browser-preview/1","model_calls":0,"policy":r.control_policy,
            "original_prompt_estimate":off.original_prompt_estimate,
            "prepared_prompt_estimate":current.prepared_prompt_estimate,
            "estimated_tokens_saved":off.original_prompt_estimate-current.prepared_prompt_estimate,
            "executed_features":r.executed_features,"fidelity_status":r.fidelity_status,
            "provider_usage":None,"provider_savings_verified":False,
            "note":"Local synthetic preview; no model call or provider usage."}


def ask(payload: BrowserRequest):
    if not payload.consent:
        raise PermissionError("Explicit paid request consent required")
    if not payload.task.strip():
        raise ValueError("Task required")
    from .universal_security import contains_sensitive
    from .security_guard import INDIRECT
    if any(contains_sensitive(v) or INDIRECT.search(v) or "\x00" in v for v in (payload.task,payload.evidence)):
        raise ValueError("Sensitive or unsafe browser input")
    item = configured(payload.provider)
    if item is None:
        raise PermissionError("Browser provider not enabled or configured")

    def sender(prompt):
        url, body, headers = provider_request(item,prompt)
        raw=_post(url,body,headers)
        return {"text":extract_answer(item.provider,raw),"usage":usage_counts(item.provider,raw)}

    # dispatch applies global policy, validates candidate and calls sender once.
    # It records metadata only; failure clears reduction and never retries.
    result = AgentAdapter(item.adapter_id).dispatch(payload.optimization_request(),sender,authorized=True)
    answer=result.get("answer")
    report=result["report"]
    usage=answer["usage"] if isinstance(answer,dict) else None
    return {"answer":answer["text"] if isinstance(answer,dict) else None, "report":report,
            "provider_usage":usage,"requested_model":item.model,
            "optimized_payload_submitted":bool(result.get("sender_returned") and report["executed_features"]),
            "original_prompt_estimate":result.get("original_prompt_estimate"),
            "prepared_prompt_estimate":result.get("prepared_prompt_estimate"),
            "provider_savings_verified":False, "model_consumption_verified":False,
            "sender_returned":result.get("sender_returned",False)}
