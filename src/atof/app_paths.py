r"""Per-user ATOF storage paths for local Team Edition deployments.

Windows installations use LOCALAPPDATA\ATOF. Existing %USERPROFILE%\.atof
installations remain readable so configuration and analytics can be migrated
without overwriting unrelated files.
"""
import os
from pathlib import Path
import shutil


def data_root():
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            return Path(local).expanduser() / "ATOF"
    return Path.home() / ".atof"


def legacy_root():
    return Path.home() / ".atof"


def runtime_root():
    root = data_root() / "runtime"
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
    migrations = (
        (legacy_root() / "control-v1.sqlite3", control_path()),
        (legacy_root() / "analytics-v1.sqlite3", analytics_path()),
        (legacy_root() / "universal" / "clients.sqlite3", universal_registry_path()),
    )
    migrated = []
    for source, destination in migrations:
        if source.is_file() and not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            migrated.append(destination)
    return migrated
