from pathlib import Path
from atof import app_paths


def test_windows_paths_and_legacy_migration(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    expected_root = app_paths.data_root(windows=True, home=tmp_path / "User")
    monkeypatch.setattr(app_paths, "data_root", lambda **kwargs: expected_root)
    legacy = tmp_path / "User/.atof"
    monkeypatch.setattr(app_paths, "legacy_root", lambda **kwargs: legacy)
    legacy.mkdir(parents=True)
    (legacy / "control-v1.sqlite3").write_bytes(b"control")
    (legacy / "analytics-v1.sqlite3").write_bytes(b"analytics")
    migrated = app_paths.migrate_legacy()
    assert app_paths.control_path() == expected_root / "control-v1.sqlite3"
    assert app_paths.analytics_path() == expected_root / "analytics-v1.sqlite3"
    assert app_paths.control_path().read_bytes() == b"control"
    assert app_paths.analytics_path().read_bytes() == b"analytics"
    assert len(migrated) == 2


def test_legacy_managed_runtime_is_selected_until_current_runtime_exists(tmp_path, monkeypatch):
    user = tmp_path / "User"
    current = tmp_path / "Local/ATOF"
    monkeypatch.setattr(app_paths, "data_root", lambda **kwargs: current)
    monkeypatch.setattr(app_paths, "legacy_root", lambda **kwargs: user / ".atof")
    legacy = user / ".atof/runtime/venv/Scripts/python.exe"
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b"python")
    assert app_paths.runtime_root() == legacy.parents[2]
    new_exe = current / "runtime/ATOF-Runtime.exe"
    new_exe.parent.mkdir(parents=True)
    new_exe.write_bytes(b"runtime")
    assert app_paths.runtime_root() == current / "runtime"


def test_legacy_runtime_manifest_is_not_copied_without_executable(tmp_path, monkeypatch):
    current = tmp_path / "Local/ATOF"
    legacy = tmp_path / "User/.atof"
    monkeypatch.setattr(app_paths, "data_root", lambda **kwargs: current)
    monkeypatch.setattr(app_paths, "legacy_root", lambda **kwargs: legacy)
    from atof import runtime
    old_runtime = legacy / "runtime"
    old_runtime.mkdir(parents=True)
    config = {"schema": runtime.SCHEMA, "id": "a" * 32, "port": 8181, "autostart": True}
    runtime.write(old_runtime, config)
    app_paths.migrate_legacy()
    assert runtime.read(current / "runtime") is None
    assert runtime.read(old_runtime) == config


def test_duplicate_manifest_reuses_existing_python_and_preserves_backup(tmp_path, monkeypatch):
    from atof import runtime
    import os
    current, legacy = tmp_path / "Local/ATOF", tmp_path / "User/.atof"
    monkeypatch.setattr(app_paths, "data_root", lambda **kwargs: current)
    monkeypatch.setattr(app_paths, "legacy_root", lambda **kwargs: legacy)
    new, old = current / "runtime", legacy / "runtime"
    new.mkdir(parents=True, mode=0o700)
    old.mkdir(parents=True, mode=0o700)
    config = {"schema": runtime.SCHEMA, "id": "b"*32, "port": 8123, "autostart": True}
    runtime.write(new, config)
    runtime.write(old, config)
    python = old / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python.parent.mkdir(parents=True)
    python.write_bytes(b"fixture")
    assert app_paths.runtime_root() == old
    runtime.write(new, {**config, "autostart": False})
    assert app_paths.runtime_root() == new
    runtime.write(new, config)
    marker = new / "runtime-distribution.json"
    marker.write_text("{}")
    assert app_paths.runtime_root() == new
    marker.unlink()
    app_paths.retire_duplicate_registration(old)
    assert not (new / "runtime.json").exists()
    backups = list(new.glob("runtime.json.migration-backup-*"))
    assert len(backups) == 1
    assert runtime.read(old) == config
    assert app_paths.runtime_root() == old
