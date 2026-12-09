from atof import phase13_verify, quick_verify


def test_frozen_quick_verification_runs_in_process(monkeypatch):
    expected = {"schema": "atof-phase13/1", "status": "PASS_LOCAL"}
    monkeypatch.setattr(quick_verify.sys, "frozen", True, raising=False)
    monkeypatch.setattr(phase13_verify, "run", lambda: expected)
    monkeypatch.setattr(
        quick_verify.subprocess,
        "run",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("subprocess used")),
    )
    assert quick_verify.automated() == expected
