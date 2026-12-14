"""Explicit, separately approved Python deployment; never a fallback from denied EXEs."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import sys
import time
import uuid

SCHEMA = "atof-python-bundle/1"
PACKAGE = "atof-intelligent-token-optimizer"
VERSION = "0.18.0"
HEX = re.compile(r"[0-9a-f]{64}")
WHEEL = re.compile(r"[A-Za-z0-9_.+-]+\.whl")
POLICY_KEY = r"Software\Policies\ATOF"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def plain(path, *, directory=False):
    path = Path(path).absolute()
    for item in (path, *path.parents):
        st = item.lstat()
        if item.is_symlink() or getattr(st, "st_file_attributes", 0) & 0x400:
            raise ValueError("Linked runtime or bundle path is forbidden")
    if (not path.is_dir() if directory else not path.is_file()):
        raise ValueError("Unexpected runtime or bundle file type")
    return path


def read_policy():
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, POLICY_KEY, 0,
                        winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
        return {name: winreg.QueryValueEx(key, name)[0] for name in (
            "ApprovedPythonExecutable", "ApprovedPythonExecutableSha256",
            "ApprovedPythonBundleSha256")}


def check_policy(policy, executable, manifest):
    if not isinstance(policy, dict):
        raise ValueError("Python deployment is not separately approved")
    approved = Path(str(policy.get("ApprovedPythonExecutable", "")))
    if not approved.is_absolute() or approved.name.lower() != "python.exe":
        raise ValueError("Approved Python executable is missing or invalid")
    executable = plain(executable)
    if os.path.normcase(str(executable)) != os.path.normcase(str(plain(approved))):
        raise ValueError("Python interpreter does not match machine approval")
    for key, target in (("ApprovedPythonExecutableSha256", executable),
                        ("ApprovedPythonBundleSha256", manifest)):
        expected = str(policy.get(key, "")).lower()
        if not HEX.fullmatch(expected) or digest(plain(target)) != expected:
            raise ValueError("Python interpreter or release does not match machine approval")


def verify_bundle(bundle, expected_digest):
    bundle = plain(bundle, directory=True)
    manifest_path = plain(bundle / "python-manifest.json")
    if manifest_path.stat().st_size > 65536 or not HEX.fullmatch(expected_digest) or digest(manifest_path) != expected_digest:
        raise ValueError("Python bundle manifest is not approved")
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (m.get("schema") != SCHEMA or m.get("runtime_version") != VERSION
            or m.get("python") != "3.11" or m.get("architecture") != "windows-x64"):
        raise ValueError("Incompatible Python bundle")
    entries = m.get("files")
    if not isinstance(entries, dict) or not 2 <= len(entries) <= 1000 or "bootstrap.py" not in entries:
        raise ValueError("Invalid Python bundle file list")
    total = 0
    wheels = []
    for name, meta in entries.items():
        if name != "bootstrap.py":
            if not name.startswith("wheelhouse/") or not WHEEL.fullmatch(name[len("wheelhouse/"):]):
                raise ValueError("Unsafe Python bundle filename")
            wheels.append(bundle / name)
        target = plain(bundle / name)
        size = target.stat().st_size
        total += size
        if (total > 256 * 1024 * 1024 or not isinstance(meta, dict)
                or type(meta.get("size")) is not int or meta["size"] != size
                or not HEX.fullmatch(str(meta.get("sha256", "")))
                or digest(target) != meta["sha256"]):
            raise ValueError("Python bundle integrity check failed")
    actual = set()
    for p in bundle.rglob("*"):
        plain(p, directory=p.is_dir())
        if p.is_file() and p != manifest_path:
            actual.add(p.relative_to(bundle).as_posix())
    if actual != set(entries) or not wheels:
        raise ValueError("Python bundle contains missing or unexpected files")
    if not any(p.name.startswith("atof_intelligent_token_optimizer-" + VERSION + "-") for p in wheels):
        raise ValueError("Matching ATOF wheel missing")
    return sorted(wheels)


def read_config(directory):
    p = directory / "runtime.json"
    if not p.exists():
        return None
    plain(p)
    if p.stat().st_size > 4096:
        raise ValueError("Runtime manifest too large")
    m = json.loads(p.read_text(encoding="utf-8"))
    if (not isinstance(m, dict) or set(m) != {"schema", "id", "port", "autostart"}
            or m["schema"] != "atof-local-runtime/1" or not isinstance(m["id"], str)
            or not re.fullmatch(r"[0-9a-f]{32}", m["id"])
            or type(m["port"]) is not int or not 1 <= m["port"] <= 65535
            or type(m["autostart"]) is not bool):
        raise ValueError("Invalid existing runtime manifest; contact support")
    return m


@contextmanager
def provision_lock(directory, name="provision.lock", timeout=120):
    import msvcrt
    p = directory / name
    try:
        p.lstat()
    except FileNotFoundError:
        pass
    else:
        plain(p)
        if p.stat().st_nlink != 1:
            raise ValueError("Linked runtime lock is forbidden")
    with p.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"\0")
            stream.flush()
        deadline = time.monotonic() + timeout
        while True:
            try:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Another runtime installation is busy")
                time.sleep(.15)
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def clean_env():
    return {k: v for k, v in os.environ.items()
            if not k.upper().startswith(("PYTHON", "PIP_"))
            and k not in ("ATOF_CONTROL_DB", "ATOF_ANALYTICS_DB", "ATOF_MCP_SMOKE_TEST")}


def call(exe, *args, timeout=90):
    result = subprocess.run([str(exe), "-I", *map(str, args)], cwd=str(Path.home()),
                            env=clean_env(), stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError("Approved Python setup step failed: " + (result.stderr or result.stdout)[-1200:])
    return result.stdout


def absent(path):
    """Do not confuse an inaccessible or linked item with a missing one."""
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    return False


def legacy_repair_config(root, legacy):
    """Read-only proof of the precise manifest-only migration defect."""
    if root == legacy:
        raise ValueError("Separate current and legacy runtime folders required")
    plain(root, directory=True)
    plain(legacy, directory=True)
    for directory in (root, legacy):
        for name in ("ATOF-Runtime.exe", "runtime-distribution.json", "python-runtime-approval.json"):
            if not absent(directory / name):
                raise ValueError("An existing deployment marker requires its own approved maintenance")
    if not absent(root / "venv"):
        raise ValueError("Current runtime contains a Python environment; no replacement attempted")
    old, duplicate = read_config(legacy), read_config(root)
    if not old or not duplicate or old != duplicate:
        raise ValueError("Registrations are not an exact duplicate; no repair attempted")
    plain(legacy / "venv", directory=True)
    plain(legacy / "venv/Scripts/python.exe")
    return old


def repair_legacy(bundle, wheels, policy, *, policy_reader):
    """Rebuild only an exact legacy duplicate using the approved base Python.

    Existing runtime identity, venv path, port, suspension and data stay intact.
    The previous environment and duplicate registration are archived, not
    deleted. No old interpreter is executed during this operation.
    """
    root = Path(os.environ["LOCALAPPDATA"]).absolute() / "ATOF/runtime"
    legacy = Path.home() / ".atof/runtime"
    legacy_repair_config(root, legacy)
    with provision_lock(root), provision_lock(legacy), provision_lock(legacy, "admin.lock", 5), provision_lock(legacy, "service.lock", 5):
        old = legacy_repair_config(root, legacy)
        # The legacy service must already be stopped; never kill a listener.
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                listener.bind(("127.0.0.1", old["port"]))
            except OSError as exc:
                raise ValueError("Registered port is occupied; close IDEs and stop the existing service safely") from exc
        check_policy(policy_reader(), Path(sys.executable), bundle / "python-manifest.json")
        wheels = verify_bundle(bundle, str(policy["ApprovedPythonBundleSha256"]).lower())
        venv = legacy / "venv"
        python = venv / "Scripts/python.exe"
        generation = uuid.uuid4().hex
        backup = legacy / ("venv-maintenance-backup-" + generation)
        duplicate = root / "runtime.json"
        archived = root / ("runtime.json.migration-backup-" + generation)
        marker = legacy / "python-runtime-approval.json"
        moved = marked = archived_duplicate = False
        try:
            venv.rename(backup)
            moved = True
            call(sys.executable, "-m", "venv", "--copies", venv, timeout=120)
            plain(python)
            call(python, "-m", "pip", "--isolated", "--disable-pip-version-check",
                 "install", "--no-index", "--no-deps", "--no-cache-dir", *wheels, timeout=180)
            call(python, "-m", "pip", "--isolated", "check")
            checked = call(python, "-c", "from importlib.metadata import version; from atof.api import health; "
                           "from atof.registry import FeatureRegistry; assert health()['status']=='ok'; "
                           "assert len(FeatureRegistry().all())==48; print(version('atof-intelligent-token-optimizer'))")
            if checked.strip() != VERSION:
                raise ValueError("Repaired runtime version mismatch")
            check_policy(policy_reader(), Path(sys.executable), bundle / "python-manifest.json")
            if read_config(root) != old or read_config(legacy) != old:
                raise ValueError("Registration changed during repair")
            # The replacement has passed the local import and integrity checks.
            # Publishing is done only now; new CLI discovery sees the original
            # legacy path, not a new runtime identity.
            with marker.open("xb") as stream:
                marked = True
                stream.write(approval_bytes(policy))
            duplicate.rename(archived)
            archived_duplicate = True
        except BaseException:
            if archived_duplicate:
                archived.rename(duplicate)
            if marked:
                marker.unlink()
            if moved:
                if venv.exists():
                    shutil.rmtree(venv)
                backup.rename(venv)
            raise
        return {"installed": True, "config": old, "running": False, "repaired": True}


def provision(bundle, *, policy_reader=read_policy, repair=False):
    if os.name != "nt" or sys.version_info[:2] != (3, 11) or struct.calcsize("P") != 8:
        raise ValueError("Approved CPython 3.11 x64 is required")
    if sys.prefix != sys.base_prefix:
        raise ValueError("Use the approved base Python, not a project environment")
    bundle = plain(bundle, directory=True)
    policy = policy_reader()
    check_policy(policy, Path(sys.executable), bundle / "python-manifest.json")
    wheels = verify_bundle(bundle, str(policy["ApprovedPythonBundleSha256"]).lower())
    if repair:
        return repair_legacy(bundle, wheels, policy, policy_reader=policy_reader)
    local = Path(os.environ["LOCALAPPDATA"]).absolute()
    plain(local, directory=True)
    root = local / "ATOF" / "runtime"
    legacy = Path.home() / ".atof" / "runtime"
    if not (root / "runtime.json").exists() and (legacy / "runtime.json").exists():
        root = legacy
    # Do not adopt unknown or linked directories; never change an EXE deployment.
    for parent in reversed((root, *root.parents)):
        if not parent.exists():
            parent.mkdir()
        plain(parent, directory=True)
    with provision_lock(root):
        if (root / "ATOF-Runtime.exe").exists() or (root / "runtime-distribution.json").exists():
            raise ValueError("An executable-mode runtime exists; Python mode will not replace it")
        old = read_config(root)
        venv = root / "venv"
        python = venv / "Scripts" / "python.exe"
        if python.exists():
            plain(python)
            if not old:
                raise ValueError("Unregistered Python environment exists; contact support")
            # Do not upgrade or execute an unidentified environment during provisioning.
            marker = root / "python-runtime-approval.json"
            if not marker.is_file() or digest(plain(marker)) != hashlib.sha256(
                    approval_bytes(policy)).hexdigest():
                raise ValueError("Existing Python runtime needs separate approved maintenance; no files changed")
            result = json.loads(call(python, "-m", "atof.runtime", "status"))
            if old["autostart"]:
                result = json.loads(call(python, "-m", "atof.runtime", "ensure"))
            return result
        if old:
            with socket.socket() as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                try:
                    sock.bind(("127.0.0.1", old["port"]))
                except OSError as exc:
                    raise ValueError("Registered port is occupied; no process will be terminated") from exc
        # Venvs are not relocatable. Build at the final path; preserve incomplete
        # contents as a backup, and restore the old manifest on failure.
        backup = None
        marker = root / "python-runtime-approval.json"
        if marker.exists():
            plain(marker)
            raise ValueError("Existing Python approval marker requires support repair")
        if venv.exists():
            plain(venv, directory=True)
            backup = root / ("venv-incomplete-" + str(time.time_ns()))
            venv.rename(backup)
        original = (root / "runtime.json").read_bytes() if old else None
        startup_attempted = False
        try:
            call(sys.executable, "-m", "venv", "--copies", venv, timeout=120)
            plain(python)
            # Install only the exact validated wheel files. No index, dependency
            # resolution, build scripts or external downloads.
            call(python, "-m", "pip", "--isolated", "--disable-pip-version-check",
                 "install", "--no-index", "--no-deps", "--no-cache-dir", *wheels, timeout=180)
            call(python, "-m", "pip", "--isolated", "check")
            check = call(python, "-c", "from importlib.metadata import version; from atof.api import health; "
                         "from atof.registry import FeatureRegistry; assert health()['status']=='ok'; "
                         "assert len(FeatureRegistry().all())==48; print(version('atof-intelligent-token-optimizer'))")
            if check.strip() != VERSION:
                raise ValueError("Installed ATOF version mismatch")
            if not old:
                call(python, "-m", "atof.runtime", "register", "--allow-alternate")
            current = read_config(root)
            if not current:
                raise RuntimeError("Runtime registration failed")
            marker.write_bytes(approval_bytes(policy))
            startup_attempted = current["autostart"]
            result = json.loads(call(python, "-m", "atof.runtime", "ensure" if current["autostart"] else "status"))
            if current["autostart"] and not result.get("running"):
                raise RuntimeError("Managed runtime health check failed")
            return result
        except BaseException:
            # Stop only the runtime we just created, before restoring registration.
            if startup_attempted and python.is_file() and (root / "runtime.json").is_file():
                try:
                    call(python, "-m", "atof.runtime", "stop")
                except Exception:
                    # Fail closed: do not delete files of a potentially live process.
                    raise RuntimeError("Setup failed and safe shutdown could not be confirmed; contact support")
            marker.unlink(missing_ok=True)
            if original is None:
                (root / "runtime.json").unlink(missing_ok=True)
            else:
                (root / "runtime.json").write_bytes(original)
            if venv.exists():
                shutil.rmtree(venv)
            if backup is not None:
                backup.rename(venv)
            raise


def approval_bytes(policy):
    return json.dumps({"schema": "atof-python-install/1", "version": VERSION,
                       "bundle_sha256": str(policy["ApprovedPythonBundleSha256"]).lower(),
                       "python_sha256": str(policy["ApprovedPythonExecutableSha256"]).lower()},
                      sort_keys=True).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--repair-legacy", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(provision(args.bundle, repair=args.repair_legacy)))
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print("Approved Python setup blocked: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
