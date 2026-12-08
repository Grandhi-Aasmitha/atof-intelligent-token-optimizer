"""Opt-in, bounded enterprise policy lease for the existing local runtime.

This is a trusted local-account configuration, not tamper-proof endpoint
management. No policy file configured means the existing standalone behavior.
"""
import json
import os
from pathlib import Path
import tempfile
import time

LEASE_SECONDS = 120


def lease_valid(value, now=None):
    now = time.time() if now is None else now
    return (isinstance(value, dict)
            and set(value) == {"revision", "enabled", "telemetry", "expires_at"}
            and type(value["revision"]) is int and value["revision"] >= 1
            and type(value["enabled"]) is bool and type(value["telemetry"]) is bool
            and type(value["expires_at"]) in (int, float)
            and now < value["expires_at"] <= now + LEASE_SECONDS + 5)


def effective():
    path = os.environ.get("ATOF_ENTERPRISE_POLICY_FILE")
    if not path:
        return {"managed": False, "enabled": True, "reason": "standalone"}
    try:
        p = Path(path).expanduser()
        if p.is_symlink() or not p.is_file():
            raise ValueError("Invalid lease file")
        with p.open("rb") as stream:
            raw = stream.read(4097)
        if len(raw) > 4096:
            raise ValueError("Oversize lease")
        value = json.loads(raw)
        if not lease_valid(value):
            raise ValueError("Invalid or expired lease")
        return {"managed": True, "enabled": value["enabled"],
                "reason": "central_policy", "revision": value["revision"]}
    except (OSError, ValueError, TypeError):
        return {"managed": True, "enabled": False, "reason": "lease_unavailable"}


def store_lease(path, value):
    if not lease_valid(value):
        raise ValueError("Invalid or expired enterprise policy")
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("Linked lease path denied")
    # Same-directory replace avoids readers seeing partially written JSON.
    fd, name = tempfile.mkstemp(prefix=".atof-policy-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
