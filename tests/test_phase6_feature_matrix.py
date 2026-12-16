import json
import pytest
from atof.structured import StructuredRequest,optimize_structured
from atof.verify_features import verify
from atof.control import set_enabled

@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"metrics.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","1")

def test_catalog_audit_covers_all_48_without_live_claims():
    info=verify()
    assert info["total"]==len({r["id"] for r in info["features"]})==48
    assert info["verification_counts"]=={"passed":32,"failed":0,"blocked":16}, info
    assert not info["native_copilot_verified"] and not info["provider_savings_verified"]
    assert all(not r["native_replacement_verified"] and not r["provider_savings_verified"] for r in info["features"])
    assert all(r["scope"] and r["verification_scope"] for r in info["features"])

def test_tool_clearing_requires_explicit_dependency_and_retrievability():
    items=[{"id":"required","text":"essential output"},
           {"id":"dependent","text":"dependency "*100,"optional":True},
           {"id":"replayable","text":"old irrelevant output "*150,"optional":True},
           {"id":"nonreplayable","text":"unique old output "*100,"optional":True}]
    req=StructuredRequest(task="Explain required output",kind="tool_results",items=items,
            authorized=True,allow_pruning=True,allowed_ids=["dependent"],
            retrievable_ids=["required","dependent","replayable"],token_budget=64)
    answer=optimize_structured(req,persist=False)
    assert answer["report"]["executed_features"]==["advanced.tool_clearing"]
    assert [x["id"] for x in answer["items"]]==["required","dependent","nonreplayable"]
    assert answer["id_map"]["replayable"] is None
    assert answer["task"]==req.task and answer["after"]<answer["before"]
    for update in ({"allowed_ids":None},{"retrievable_ids":None},{"allow_pruning":False},{"optimization_enabled":False}):
        skipped=optimize_structured(req.model_copy(update=update),persist=False)
        assert skipped["items"]==[x.model_dump() for x in req.items] and not skipped["stages"]
    set_enabled(False)
    assert not optimize_structured(req,persist=False)["stages"]

def test_tool_call_plan_dedup_never_executes_calls_and_retains_protected():
    call=json.dumps({"tool":"read_file","arguments":{"path":"src/app.py"},"scope":"approved-read"})
    req=StructuredRequest(task="Explain code",kind="tool_calls",authorized=True,
        items=[{"id":"first","text":call},{"id":"alias","text":call,"optional":True},
               {"id":"protected","text":call,"optional":True},
               {"id":"different","text":call.replace("app.py","other.py"),"optional":True}],
        allowed_ids=["protected"],allow_deduplication=True,idempotent_batch=True,token_budget=64)
    result=optimize_structured(req,persist=False)
    assert result["report"]["executed_features"]==["agent.tool_call"]
    assert result["id_map"]=={"first":"first","alias":"first","protected":"protected","different":"different"}
    assert [x["id"] for x in result["items"]]==["first","protected","different"]
    assert result["caller_must_apply"] and not result["model_consumption_verified"]
    for update in ({"idempotent_batch":False},{"allowed_ids":None},{"allow_deduplication":False},{"optimization_enabled":False}):
        assert not optimize_structured(req.model_copy(update=update),persist=False)["stages"]
    with pytest.raises(PermissionError):
        optimize_structured(req.model_copy(update={"authorized":False}),persist=False)

def test_policy_rechecked_before_structured_delivery(monkeypatch):
    import atof.structured as structured
    from atof.verify_structured import fixtures
    request=StructuredRequest(task="Review",authorized=True,**fixtures()[-1][1])
    states=iter([{"available":True,"settings":{"enabled":True}},{"available":True,"settings":{"enabled":False}}])
    monkeypatch.setattr(structured,"snapshot",lambda:next(states))
    result=structured.optimize_structured(request,persist=False)
    assert result["before"]==result["after"] and result["report"]["control_policy"]=="disabled"
    assert result["items"]==[x.model_dump() for x in request.items]
    assert not result["stages"] and result["report"]["estimated_reduction_tokens"] is None
