from pathlib import Path
from atof import app_paths


def test_windows_paths_and_legacy_migration(tmp_path, monkeypatch):
    monkeypatch.setattr(app_paths.os, "name", "nt")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setattr(app_paths.Path, "home", lambda: tmp_path / "User")
    legacy = tmp_path / "User/.atof"
    legacy.mkdir(parents=True)
    (legacy / "control-v1.sqlite3").write_bytes(b"control")
    (legacy / "analytics-v1.sqlite3").write_bytes(b"analytics")
    migrated = app_paths.migrate_legacy()
    assert app_paths.control_path() == tmp_path / "Local/ATOF/control-v1.sqlite3"
    assert app_paths.analytics_path() == tmp_path / "Local/ATOF/analytics-v1.sqlite3"
    assert app_paths.control_path().read_bytes() == b"control"
    assert app_paths.analytics_path().read_bytes() == b"analytics"
    assert len(migrated) == 2
