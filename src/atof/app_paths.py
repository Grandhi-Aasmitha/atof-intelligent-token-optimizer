r"""Per-user ATOF storage paths for local Team Edition deployments.

Windows installations use LOCALAPPDATA\ATOF. Existing %USERPROFILE%\.atof
installations remain readable so configuration and analytics can be migrated
without overwriting unrelated files.
"""
import os
from pathlib import Path
import shutil


def data_root(*, windows=None, home=None):
    windows = os.name == "nt" if windows is None else windows
    home = Path.home() if home is None else Path(home)
    if windows:
        local = os.environ.get("LOCALAPPDATA")
        if local:
            return Path(local).expanduser() / "ATOF"
    return home / ".atof"


def legacy_root(*, home=None):
    return (Path.home() if home is None else Path(home)) / ".atof"


def _contains_runtime(path):
    return any((
        (path / "runtime.json").is_file(),
        (path / "ATOF-Runtime.exe").is_file(),
        (path / "venv" / "Scripts" / "python.exe").is_file(),
        (path / "venv" / "bin" / "python").is_file(),
    ))


def runtime_root():
    root = data_root() / "runtime"
    previous = legacy_root() / "runtime"
    if not _contains_runtime(root) and _contains_runtime(previous):
        return previous
    root.mkdir(parents=True, exist_ok=True)
    return root


def control_path():
    return data_root() / "control-v1.sqlite3"


def analytics_path():
    return data_root() / "analytics-v1.sqlite3"


def universal_registry_path():
    return data_root() / "universal" / "clients.sqlite3"


def migrate_legacy():
    """Copy compatible legacy SQLite state once; never replace new data."""
    if data_root() == legacy_root():
        return []
    migrations = [
        (legacy_root() / "control-v1.sqlite3", control_path()),
        (legacy_root() / "analytics-v1.sqlite3", analytics_path()),
        (legacy_root() / "universal" / "clients.sqlite3", universal_registry_path()),
    ]
    current_runtime = data_root() / "runtime"
    legacy_manifest = legacy_root() / "runtime" / "runtime.json"
    current_manifest = current_runtime / "runtime.json"
    if not current_manifest.exists() and legacy_manifest.is_file() and not legacy_manifest.is_symlink():
        from .runtime import read, write
        configuration = read(legacy_manifest.parent)
        if configuration:
            current_runtime.mkdir(parents=True, exist_ok=True)
            write(current_runtime, configuration)
    migrated = []
    for source, destination in migrations:
        if source.is_file() and not source.is_symlink() and not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            migrated.append(destination)
    return migrated
