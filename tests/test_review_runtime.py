from fastapi.testclient import TestClient
from atof.api.api import app
from atof.optimizers.review_runtime import OwnedRuntime, Receipt, compact_facts, review

def test_five_review_fixtures():
    result=review()
    assert result["passed"]==result["total"]==5,result
    assert not result["provider_savings_verified"]
    assert result["mode"]=="offline_simulated_provider"
    assert len(result["matched_rag_trials"])==2
    assert all(x["quality_terms_passed"] for x in result["matched_rag_trials"])
    assert TestClient(app).post("/v1/verification/review-five").json()["passed"]==5

def test_cache_scope_ttl_off_revision_and_quality():
    now=[0];enabled=[True];sent=[]
    def send(body):
        sent.append(body)
        return Receipt("fact",100,10,None,"fixture")
    rt=OwnedRuntime(send,"model","scope",ttl=5,clock=lambda:now[0],policy=lambda:enabled[0])
    def ask(revision="r",**kw):return rt.ask("question","fact",required=("fact",),cacheable=True,revision=revision,**kw)
    assert not ask()["cache_hit"]
    assert ask()["cache_hit"]
    assert not ask("new")["cache_hit"]
    now[0]=6
    assert not ask()["cache_hit"]
    enabled[0]=False
    assert not ask()["cache_hit"]
    enabled[0]=True
    assert not ask()["cache_hit"]
    assert len(sent)==5
    other=OwnedRuntime(send,"model","other",policy=lambda:True)
    assert not other.ask("question","fact",required=("fact",),cacheable=True,revision="r")["cache_hit"]
    bad=OwnedRuntime(lambda body:Receipt("partial",100,16,0,"fixture",False),"model","scope",policy=lambda:True)
    for _ in range(2):
        result=bad.ask("question","fact",required=("fact",),cacheable=True,revision="r",output_cap=16)
        assert not result["quality_passed"] and not result["cache_hit"]

def test_fact_compaction_preserves_conflicts_and_order():
    rows=[{"subject":"a","predicate":"value","object":str(i%2)} for i in range(30)]
    import json
    result=compact_facts(rows)
    d=json.loads(result["prepared"])
    assert [dict(zip(d["fields"],r)) for r in d["facts"]]==rows
    assert compact_facts(rows,enabled=False)["before"]==compact_facts(rows,enabled=False)["after"]

def test_prompt_cache_missing_receipt_and_off_cap():
    bodies=[]
    def send(body):
        bodies.append(body)
        return Receipt("fact",100,10,None,"fixture")
    rt=OwnedRuntime(send,"m","s",policy=lambda:True)
    on=rt.ask("q","fact",prefix="prefix",prompt_cache=True,output_cap=32,required=("fact",))
    off=rt.ask("q","fact",prefix="prefix",prompt_cache=True,output_cap=32,enabled=False)
    assert "prompt_cache_key" in bodies[0] and "prompt_cache_key" not in bodies[1]
    assert "core.prompt_caching" not in on["features"]
    assert bodies[0]["max_output_tokens"]==32 and bodies[1]["max_output_tokens"]==256
