import pytest
from atof.models import OptimizeRequest, OptimizationReport, FeatureDecision
from atof.detection import detect
from atof.service import optimize
from atof.reporting import applied_response
from atof.engines.registry import EngineRegistry
from atof.engines.base import PluginSpec, EngineResult
from atof.orchestrator import run_pipeline
from atof.legacy.tokens import estimate_text
from atof.control import set_enabled

ERROR="heartbeat ok\n"*150+"RuntimeError: database unavailable"
TEST="test_ok PASSED\n"*130+"test_bad FAILED\nE AssertionError: wrong total"

@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    monkeypatch.setenv("ATOF_CONTROL_DB",str(tmp_path/"control.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_DB",str(tmp_path/"analytics.db"))
    monkeypatch.setenv("ATOF_ANALYTICS_ENABLED","1")

def test_intent_precedes_evidence_size_and_plan_matches_execution():
    req=OptimizeRequest(task="Analyze the error log",error_output=ERROR,
                        test_output=TEST*10,max_optimizers=1)
    plan=detect(req)
    assert plan["selected_features"]==["coding.error_context"]
    assert plan["selection_policy"]["estimated_evidence_tokens"]["test_output"]>plan["selection_policy"]["estimated_evidence_tokens"]["error_output"]
    response=optimize(req)
    assert response.report.selection_policy["selected_features"]==plan["selected_features"]
    assert response.report.executed_features==plan["selected_features"]
    assert TEST*10 in response.optimized_context
    assert "RuntimeError: database unavailable" in response.optimized_context
    projected=applied_response(response)
    assert any(d.reason=="optimizer_execution_limit" for d in projected.report.diagnostic_decisions)

def test_larger_evidence_wins_when_task_has_no_specific_match():
    req=OptimizeRequest(task="Investigate",error_output="RuntimeError: x",test_output=TEST*10,max_optimizers=1)
    assert detect(req)["selected_features"]==["coding.test_log"]

@pytest.mark.parametrize("task",["Return the entire log","Print the raw output","Copy the log verbatim","Analyze without truncating","Do not omit anything"])
def test_exact_reproduction_blocks_normal_and_forced_selection(task):
    req=OptimizeRequest(task=task,error_output=ERROR,feature_override="coding.error_context")
    plan=detect(req)
    assert plan["selection_policy"]["preservation_required"] is True
    assert not plan["selected_features"]
    assert any(d["reason"]=="exact_evidence_requested" for d in plan["decisions"])
    assert optimize(req).optimized_context is None

def test_normal_read_only_analysis_is_not_confused_with_exact_reproduction():
    req=OptimizeRequest(task="Analyze the error log. Do not modify files.",error_output=ERROR)
    assert not detect(req)["selection_policy"]["preservation_required"]
    assert optimize(req).report.executed_features==["coding.error_context"]

def test_no_evidence_off_and_unsupported_keep_original():
    assert not detect(OptimizeRequest(task="Review the error log"))["selected_features"]
    assert not detect(OptimizeRequest(task="Debug",error_output=ERROR,agent="copilot"))["selected_features"]
    set_enabled(False)
    req=OptimizeRequest(task="Debug",error_output=ERROR)
    assert not detect(req)["selected_features"]
    assert optimize(req).optimized_context is None

def test_same_evidence_slot_not_selected_twice():
    class Plugin:
        def __init__(self,ident,priority):
            self.feature_id=ident
            self.spec=PluginSpec(ident,"context",priority,validator=lambda a,b:True)
    engines=EngineRegistry([Plugin("future.a",20),Plugin("future.b",10)])
    plan=detect(OptimizeRequest(task="Summarize",context="text"),engines=engines)
    assert plan["selected_features"]==["future.a"]
    assert plan["decisions"][1]["reason"]=="evidence_slot_already_selected"

def test_plugin_mutation_and_untrusted_estimates_cannot_corrupt_original():
    class Plugin:
        feature_id="future.mutate"
        spec=PluginSpec(feature_id,"context",100,validator=lambda a,b:True)
        def optimize(self,request):
            request.tool_output="MUTATED"
            request.context="MUTATED"
            return EngineResult("x"*500,9999,1)
    req=OptimizeRequest(task="Summarize",context="short",tool_output="original output")
    engines=EngineRegistry([Plugin()])
    report=OptimizationReport(request_id="test",intent="general",agent="custom_api",original_estimated_tokens=0)
    result=run_pipeline(req,[FeatureDecision(feature_id="future.mutate",status="selected",reason="test")],report,engines)
    assert result.optimized_context is None
    assert req.context=="short" and req.tool_output=="original output"

def test_policy_rechecked_after_engine_execution(monkeypatch):
    import atof.delivery as delivery
    monkeypatch.setattr(delivery,"policy_enabled",lambda agent=None:False)
    req=OptimizeRequest(task="Debug error",error_output=ERROR)
    result=optimize(req)
    assert result.optimized_context is None
    assert result.report.control_policy=="disabled"
    assert not result.report.executed_features
    assert result.report.estimated_reduction_tokens is None
    assert any(d.reason=="policy_disabled_before_delivery" for d in result.report.decisions)
