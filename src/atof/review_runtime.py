"""Bounded review runtime for five optimizers.

Owned single-user, single-process requests only. No native-chat interception.
Offline fixtures never contact an external provider. Live review is explicit,
uses synthetic public facts only, and sends no private repository data.
"""
from collections import OrderedDict
from dataclasses import dataclass
from hashlib import sha256
import argparse
import json
import os
import re
import time
from typing import Callable
from .legacy.tokens import estimate_text
from .structured import StructuredRequest, optimize_structured
from .control import snapshot
from .universal_security import contains_sensitive

PREVIEWS={
    "core.semantic_compression":"Lossless fact-record compaction; no free-text paraphrase guarantee",
    "core.prompt_caching":"Owned Responses prefix routing and cache receipt observation",
    "core.response_cache":"Explicit cacheable single-turn requests; scoped TTL exact-match memory cache",
    "core.output_token":"Owned Responses output budget with completed-answer quality gate",
}

def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)

def digest(value):
    return sha256(canonical(value).encode("utf-8")).hexdigest()

def compact_facts(records, *, enabled=True):
    """Lossless compact representation of typed independent facts.

    No inference, paraphrasing or conflict resolution. Preserve order, all values,
    and duplicate facts; factor out repetitive field labels with a declared schema.
    Caller must explicitly supply factual records, not arbitrary instructions.
    """
    keys=("subject","predicate","object")
    if not isinstance(records,list) or not 1<=len(records)<=128:
        raise ValueError("Expected 1–128 typed facts")
    if any(not isinstance(r,dict) or set(r)!=set(keys) or
           any(not isinstance(r[k],str) or not 1<=len(r[k])<=2000 for k in keys) for r in records):
        raise ValueError("Invalid fact record")
    original=canonical(records)
    candidate=canonical({"fields":list(keys),"facts":[[r[k] for k in keys] for r in records]})
    decoded=json.loads(candidate)
    reconstructed=[dict(zip(decoded["fields"],row)) for row in decoded["facts"]]
    before,after=estimate_text(original),estimate_text(candidate)
    used=bool(enabled and reconstructed==records and after<before)
    return {"prepared":candidate if used else original,"before":before,"after":after if used else before,
            "applied":used,"round_trip_verified":reconstructed==records}

def retrieve(items,task, *, enabled=True, diagnostic=False):
    request=StructuredRequest(task=task,kind="retrieval",items=items,authorized=True,
        allow_pruning=True,top_k=2,optimization_enabled=enabled)
    return optimize_structured(request,persist=False,diagnostic=diagnostic)

@dataclass(frozen=True)
class Receipt:
    answer:str
    input_tokens:int
    output_tokens:int
    cached_input_tokens:int|None
    source:str
    completed:bool=True

def valid_receipt(r):
    return (isinstance(r,Receipt) and isinstance(r.answer,str) and len(r.answer)<=200000
        and bool(r.answer.strip()) and type(r.completed) is bool
        and all(type(v) is int and 0<=v<=50_000_000 for v in (r.input_tokens,r.output_tokens))
        and (r.cached_input_tokens is None or type(r.cached_input_tokens) is int
             and 0<=r.cached_input_tokens<=r.input_tokens))

class OwnedRuntime:
    """One approved identity/model instance. Not a multi-user/shared HTTP cache.

    Only explicit cacheable pure questions, exact input/config and revision,
    no tools, no mutable external state. No persistence. OFF clears cache on
    next use, bypasses all runtime controls and calls the normal sender once.
    """
    def __init__(self,sender:Callable,model:str,scope:str,*,ttl=60,capacity=32,clock=time.monotonic,policy=None):
        if not model or not scope or not 0<ttl<=300 or not 1<=capacity<=128:
            raise ValueError("Model, authorization scope and bounded cache required")
        self.sender,self.model,self.scope=sender,model,scope
        self.ttl,self.capacity,self.clock=ttl,capacity,clock
        self.cache=OrderedDict()
        self.policy=policy or (lambda: (lambda s:s["available"] and s["settings"]["enabled"])(snapshot()))

    def invalidate_cache(self):
        """Owner must call when identity/scope permissions or source revisions change."""
        self.cache.clear()

    def ask(self,task,evidence,*,prefix="",required=(),enabled=True,cacheable=False,
            revision=None,prompt_cache=False,output_cap=None,baseline_cap=256,original_identity=None):
        if not isinstance(task,str) or not task.strip() or not isinstance(evidence,str) or not isinstance(prefix,str):
            raise ValueError("Invalid request")
        if len(task)+len(evidence)+len(prefix)>300000 or not 16<=baseline_cap<=4096:
            raise ValueError("Request exceeds bounds")
        if output_cap is not None and (type(output_cap) is not int or not 16<=output_cap<=baseline_cap):
            raise ValueError("Invalid output cap")
        active=bool(enabled and self.policy())
        if not active:self.cache.clear()
        prompt=prefix+"\n\nTask:\n"+task+"\n\nEvidence:\n"+evidence
        sensitive=any(contains_sensitive(value) for value in (task,evidence,prefix,*required))
        cap=output_cap if active and output_cap is not None else baseline_cap
        body={"model":self.model,"input":prompt,"max_output_tokens":cap,"store":False}
        # On models supporting explicit prefix routing, use an opaque stable
        # key. A cache key is NOT proof of a cache hit. Prefix itself unchanged.
        sensitive=any(contains_sensitive(value) for value in (task,evidence,prefix,*required))
        if active and not sensitive and prompt_cache and prefix:
            body["prompt_cache_key"]=digest([self.scope,self.model,prefix])
        allowed_cache=bool(active and not sensitive and cacheable and isinstance(revision,str) and revision and required)
        key=digest([self.scope,revision,original_identity,body,list(required)])
        now=self.clock()
        for k in list(self.cache):
            if self.cache[k][0]<=now:del self.cache[k]
        if allowed_cache and self.policy() and key in self.cache:
            _,answer=self.cache[key]
            self.cache.move_to_end(key)
            return {"answer":answer,"cache_hit":True,"model_calls":0,"input_tokens":0,"output_tokens":0,
                    "cached_input_tokens":None,"source":"local_exact_response_cache","quality_passed":True,
                    "output_cap":cap,"prompt_cache_requested":"prompt_cache_key" in body,
                    "features":["core.response_cache"],"provider_savings_verified":False}
        r=self.sender(body)
        if not valid_receipt(r):raise RuntimeError("Missing or invalid usage receipt")
        quality=bool(r.completed and all(t.casefold() in r.answer.casefold() for t in required))
        if allowed_cache and quality and self.policy() and not contains_sensitive(r.answer):
            self.cache[key]=(self.clock()+self.ttl,r.answer)
            self.cache.move_to_end(key)
            while len(self.cache)>self.capacity:self.cache.popitem(last=False)
        features=[]
        if "prompt_cache_key" in body and r.cached_input_tokens is not None and r.cached_input_tokens>0:
            features.append("core.prompt_caching")
        if active and output_cap is not None and cap<baseline_cap and quality:
            features.append("core.output_token") # accepted control; not proven reduction
        return {"answer":r.answer,"cache_hit":False,"model_calls":1,
                "input_tokens":r.input_tokens,"output_tokens":r.output_tokens,
                "cached_input_tokens":r.cached_input_tokens,"source":r.source,
                "quality_passed":quality,"output_cap":cap,"prompt_cache_requested":"prompt_cache_key" in body,
                "features":features,"provider_savings_verified":False}

def fake_sender():
    seen=set()
    def send(body):
        key=body.get("prompt_cache_key")
        cached=min(1024,estimate_text(body["input"])) if key and key in seen else 0
        if key:seen.add(key)
        output=min(body["max_output_tokens"],120)
        return Receipt("Database timeout: check connection pool.",estimate_text(body["input"]),output,
                       cached,"simulated_provider_fixture")
    return send

def live_sender(key):
    # Explicit approved API access. Fixed destination, no redirects or retry.
    import httpx
    if not key:raise ValueError("OPENAI_API_KEY is required")
    def send(body):
        with httpx.Client(follow_redirects=False,trust_env=False,timeout=60) as client:
            response=client.post("https://api.openai.com/v1/responses",json=body,
                                 headers={"Authorization":"Bearer "+key})
            if response.status_code!=200:raise RuntimeError("Provider request failed; no retry")
            result=response.json()
        usage=result.get("usage") or {}
        details=usage.get("input_tokens_details") or {}
        answer="\n".join(c["text"] for item in result.get("output",[]) if item.get("type")=="message"
                         for c in item.get("content",[]) if c.get("type")=="output_text" and isinstance(c.get("text"),str))
        return Receipt(answer or "[No complete answer]",usage.get("input_tokens"),usage.get("output_tokens"),
                       details.get("cached_tokens"),"openai.responses.usage",result.get("status")=="completed" and bool(answer.strip()))
    return send

def review(*,model="fixture",sender=None,live=False):
    if live and sender is None:raise ValueError("Explicit live sender required")
    send=sender or fake_sender()
    runtime=OwnedRuntime(send,model,"public-review-fixtures",policy=lambda:True)
    rows=[]
    required=("database","timeout")
    task="What is the root cause? Answer briefly, mention database and timeout."
    fact="The application failed due to a database connection timeout."
    items=[{"id":"required","text":fact},
           {"id":"related","text":"Check the connection pool.","optional":True,"score":.9},
           {"id":"unrelated","text":"Unrelated office supplies and inventory. "*180,"optional":True,"score":.05}]
    def add(fid,passed,before,after,metric,scope,**extra):
        rows.append(dict(feature=fid,passed=bool(passed),before=before,after=after,
                         metric=metric,scope=scope,**extra))
    off=retrieve(items,task,enabled=False,diagnostic=True)
    on=retrieve(items,task,diagnostic=True)
    good=on["after"]<off["after"] and on["report"]["executed_features"]==["core.rag_retrieval"] and [x["id"] for x in on["items"]]==["required","related"]
    add("core.rag_retrieval",good,off["after"],on["after"],"estimated input tokens","structured retrieval; required chunk retained")
    facts=[{"subject":"Application "+str(i),"predicate":"failure reason","object":"database timeout"} for i in range(40)]
    compressed=compact_facts(facts);raw=compact_facts(facts,enabled=False)
    add("core.semantic_compression",compressed["applied"] and compressed["round_trip_verified"],raw["after"],compressed["after"],
        "estimated input tokens","typed fact compression only; exact reconstruction")
    # Cache test: repeated long static prefix; different suffixes. A live hit
    # is an observation, not proof the routing key caused it.
    prefix=("Public test reference: database timeout troubleshooting and connection pool checks. "*220)
    a=runtime.ask(task,fact,prefix=prefix,required=required,prompt_cache=True)
    b=runtime.ask(task,fact+" Review again.",prefix=prefix,required=required,prompt_cache=True)
    add("core.prompt_caching",b["cached_input_tokens"] is not None and b["cached_input_tokens"]>0 and b["quality_passed"],
        a["cached_input_tokens"],b["cached_input_tokens"],"cached input tokens (not savings)",
        "provider cache receipt" if live else "simulated cache receipt",model_calls=2)
    first=runtime.ask(task,fact,required=required,cacheable=True,revision="fixture-v1")
    second=runtime.ask(task,fact,required=required,cacheable=True,revision="fixture-v1")
    add("core.response_cache",first["quality_passed"] and second["cache_hit"] and second["answer"]==first["answer"],
        first["model_calls"],second["model_calls"],"model calls for repeated request","single-process scoped exact-match cache")
    off_output=runtime.ask(task,fact,enabled=False,required=required)
    on_output=runtime.ask(task,fact,required=required,output_cap=96)
    add("core.output_token",on_output["quality_passed"] and off_output["quality_passed"] and on_output["output_tokens"]<off_output["output_tokens"],
        off_output["output_tokens"],on_output["output_tokens"],"output tokens","completed response and required terms; cap 96 vs 256")
    # Matched same-model A/B on the RAG fixture. Report actual observations only
    # when actual live calls succeeded, keep cache observations visible.
    pairs=[]
    for order in ("AB","BA"):
        payloads={"A":off["prepared_input"],"B":on["prepared_input"]}
        results={arm:runtime.ask(task,payloads[arm],enabled=False,required=required) for arm in order}
        a,b=results["A"],results["B"]
        pairs.append({"order":order,"baseline":{k:v for k,v in a.items() if k!="answer"},
                      "optimized":{k:v for k,v in b.items() if k!="answer"},
                      "quality_terms_passed":a["quality_passed"] and b["quality_passed"],
                      "input_token_difference":a["input_tokens"]-b["input_tokens"],
                      "total_token_difference":a["input_tokens"]+a["output_tokens"]-b["input_tokens"]-b["output_tokens"]})
    return {"mode":"live_provider_observations" if live else "offline_simulated_provider",
        "model":model,"passed":sum(r["passed"] for r in rows),"total":len(rows),"results":rows,
        "matched_rag_trials":pairs,"provider_savings_verified":False,
        "caveat":"Fixtures and required-term checks only; no causal billing, native chat or full semantic quality proof."}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live",action="store_true")
    p.add_argument("--confirm-paid",action="store_true")
    p.add_argument("--model")
    a=p.parse_args(argv)
    if a.live:
        if not a.confirm_paid or not a.model or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}",a.model):
            p.error("Live tests require --model and --confirm-paid")
        if not os.getenv("OPENAI_API_KEY"):p.error("Set an approved OPENAI_API_KEY in the environment")
    try:
        result=review(model=a.model or "fixture",sender=live_sender(os.getenv("OPENAI_API_KEY")) if a.live else None,live=a.live)
        print(json.dumps(result,indent=2))
        return 0 if result["passed"]==result["total"] else 1
    except Exception:
        print("Review failed: check approved provider access, model support and receipt availability.")
        return 2

if __name__=="__main__":raise SystemExit(main())
