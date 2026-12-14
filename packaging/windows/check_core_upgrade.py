"""Read-only preflight for independently authorized legacy Core maintenance."""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import sys


def regular(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not path.is_file() or path.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("Unsafe runtime file: " + path.name)
    return True


def manifest(root):
    p = root / "runtime.json"
    if not regular(p):
        return None
    if p.stat().st_size > 4096:
        raise ValueError("Invalid manifest size")
    m = json.loads(p.read_text(encoding="utf-8"))
    if (not isinstance(m, dict) or set(m) != {"schema", "id", "port", "autostart"}
            or m["schema"] != "atof-local-runtime/1" or not isinstance(m["id"], str)
            or not re.fullmatch("[a-f0-9]{32}", m["id"]) or type(m["port"]) is not int
            or not 1 <= m["port"] <= 65535 or type(m["autostart"]) is not bool):
        raise ValueError("Invalid runtime registration")
    return m


def check(*, before_stop=False):
    legacy = Path.home() / ".atof" / "runtime"
    current = Path(os.environ["LOCALAPPDATA"]) / "ATOF" / "runtime"
    if Path(sys.executable).absolute() != (legacy / "venv/Scripts/python.exe").absolute():
        raise ValueError("Use the installed legacy Python interpreter")
    for root in (legacy, current):
        for parent in (root / "venv/Scripts", root / "venv", root, *root.parents):
            if parent.exists() and (parent.is_symlink() or getattr(parent.lstat(), "st_file_attributes", 0) & 0x400):
                raise ValueError("Linked runtime path")
        for marker in ("ATOF-Runtime.exe", "runtime-distribution.json", "python-runtime-approval.json"):
            if regular(root / marker):
                raise ValueError("Existing approved distribution requires its own maintenance process")
    if regular(current / "venv/Scripts/python.exe"):
        raise ValueError("A second managed Python installation exists")
    old, new = manifest(legacy), manifest(current)
    if new is not None and old != new:
        raise ValueError("Conflicting runtime registration; contact support")
    if old is not None and not before_stop:
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind(("127.0.0.1", old["port"]))
    print("Core maintenance preflight passed; no runtime configuration changed")


if __name__ == "__main__":
    try:
        parser=argparse.ArgumentParser()
        parser.add_argument('--before-stop',action='store_true')
        check(before_stop=parser.parse_args().before_stop)
    except (OSError, ValueError, KeyError) as error:
        print("Core maintenance blocked: " + str(error), file=sys.stderr)
        sys.exit(1)
