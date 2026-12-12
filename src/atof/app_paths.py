r"""Per-user ATOF storage paths for local Team Edition deployments.

Windows installations use LOCALAPPDATA\ATOF. Existing %USERPROFILE%\.atof
installations remain readable so configuration and analytics can be migrated
without overwriting unrelated files.
"""
import os
from pathlib import Path
import shutil
import stat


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


def _regular_or_missing(path):
    """Missing is distinct from unsafe or inaccessible."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if (not stat.S_ISREG(info.st_mode) or path.is_symlink()
            or getattr(info, "st_file_attributes", 0) & 0x400):
        raise ValueError("Unsafe managed runtime file: " + path.name)
    return True


def _has_executable(directory):
    return _regular_or_missing(directory / "ATOF-Runtime.exe") or _regular_or_missing(
        directory / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))


def runtime_root():
    root = data_root() / "runtime"
    previous = legacy_root() / "runtime"
    if root != previous:
        # A previous release copied only the legacy manifest. Recover only
        # an exact duplicate of an existing managed Python registration,
        # never a different installation, a denied publisher, or a damaged
        # installed distribution. Keep both manifests and all data intact.
        if _regular_or_missing(root / "runtime.json") and not _has_executable(root):
            if (_regular_or_missing(previous / "runtime.json") and _has_executable(previous)
                    and not _regular_or_missing(previous / "ATOF-Runtime.exe")
                    and not any(_regular_or_missing(p / marker) for p in (root, previous)
                                for marker in ("runtime-distribution.json", "python-runtime-approval.json"))):
                from .runtime import read, private, interpreter
                private(root)
                private(previous)
                if read(root) == read(previous):
                    candidate = interpreter(previous)
                    if candidate.resolve() != candidate.absolute():
                        raise ValueError("Unsafe legacy interpreter path")
                    return previous
        if (not _contains_runtime(root) and not any(_regular_or_missing(root / marker)
                for marker in ("runtime-distribution.json", "python-runtime-approval.json"))
                and _contains_runtime(previous)):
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
    # Never copy a registration without its executable. Virtual environments
    # cannot be relocated by copying; reuse the original runtime in place.
    migrated = []
    for source, destination in migrations:
        if source.is_file() and not source.is_symlink() and not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            migrated.append(destination)
    return migrated


def retire_duplicate_registration(directory):
    """Archive a confirmed manifest-only migration before changing its state.

    Only the selected installed interpreter invokes this operation. No
    executable is installed, no policy is changed, and no data is deleted.
    """
    from .runtime import read, lock
    import uuid
    current = data_root() / "runtime"
    previous = legacy_root() / "runtime"
    if current == previous or directory != previous:
        return
    with lock(current, "provision.lock"):
        with lock(previous, "provision.lock"):
            if runtime_root() != previous:
                raise ValueError("Runtime registration changed; retry discovery")
            manifest = current / "runtime.json"
            if not _regular_or_missing(manifest):
                return
            if read(current) != read(previous) or _has_executable(current):
                raise ValueError("Conflicting runtime registrations; contact support")
            manifest.rename(current / ("runtime.json.migration-backup-" + uuid.uuid4().hex))
