from types import SimpleNamespace
import json
from atof import quick_verify


def test_frozen_quick_verification_runs_in_isolated_runtime_process(monkeypatch):
    expected = {"schema": "atof-phase13/1", "status": "PASS_LOCAL"}
    monkeypatch.setattr(quick_verify.sys, "frozen", True, raising=False)
    calls=[]
    monkeypatch.setattr(quick_verify.subprocess,"run",lambda *args,**kwargs:(calls.append((args,kwargs)) or SimpleNamespace(stdout=json.dumps(expected),returncode=0)))
    assert quick_verify.automated() == expected
    assert calls[0][0][0] == [quick_verify.sys.executable,"verify"]
    assert calls[0][1]["timeout"]==90
