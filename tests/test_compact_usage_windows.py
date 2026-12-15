"""Rolling usage estimates are shared, bounded and independent of billing."""
from contextlib import closing
from atof.universal_security import Registry


def test_rolling_daily_weekly_monthly_retained_usage(tmp_path):
    registry = Registry(tmp_path / "usage.sqlite")
    with closing(registry.connect()) as db, db:
        for age, before, after, event in [
            ("-2 hours", 100, 40, "candidate_returned"),
            ("-12 hours", 200, 100, "candidate_returned"),
            ("-3 days", 300, 100, "candidate_returned"),
            ("-20 days", 400, 100, "candidate_returned"),
            ("-31 days", 500, 100, "candidate_returned"),
            ("-2 hours", 900, 100, "original_returned"),
            ("-2 hours", 100, 200, "candidate_returned"),
            ("+1 day", 1000, 1, "candidate_returned"),
        ]:
            db.execute("""INSERT INTO activity(client_id,at,event,before_tokens,after_tokens,features,reason)
                       VALUES ('fixture',datetime('now',?),?,?,?,'[]','')""",
                       (age,event,before,after))
    windows = registry.usage()["windows"]
    assert windows["five_hours"]["saved"] == 60
    assert windows["one_day"]["saved"] == 160
    assert windows["seven_days"]["saved"] == 360
    assert windows["thirty_days"]["saved"] == 660
    assert windows["thirty_days"]["before"] == 1000
    assert windows["thirty_days"]["after"] == 340
    assert windows["thirty_days"]["reduction_pct"] == 66.0
    assert Registry(registry.path).usage()["windows"] == windows
    assert registry.usage()["provider_savings_verified"] is False


def test_empty_rolling_usage_is_unavailable(tmp_path):
    usage = Registry(tmp_path / "empty.sqlite").usage()
    for key in ("one_day", "thirty_days"):
        assert usage["windows"][key]["requests"] == 0
        assert usage["windows"][key]["saved"] is None
        assert usage["windows"][key]["reduction_pct"] is None
