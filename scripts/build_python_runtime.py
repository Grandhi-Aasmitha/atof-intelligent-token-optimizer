"""Build a separate offline CPython 3.11 x64 deployment bundle."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("Python bundle output must be empty")
    wheelhouse = output / "wheelhouse"
    wheelhouse.mkdir()
    subprocess.run([sys.executable, "-m", "pip", "wheel", "--only-binary=:all:",
                    "--wheel-dir", str(wheelhouse), str(ROOT)], check=True)
    shutil.copyfile(ROOT / "packaging/windows/python_bootstrap.py", output / "bootstrap.py")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    paths = [output / "bootstrap.py", *sorted(wheelhouse.glob("*.whl"))]
    manifest = {"schema": "atof-python-bundle/1", "runtime_version": version,
                "python": "3.11", "architecture": "windows-x64",
                "files": {p.relative_to(output).as_posix(): {
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "size": p.stat().st_size} for p in paths}}
    target = output / "python-manifest.json"
    target.write_text(json.dumps(manifest, sort_keys=True, indent=2), encoding="utf-8")
    print("Python bundle manifest SHA256:", hashlib.sha256(target.read_bytes()).hexdigest())
    print("Approval is external to this build; no organization approval is inferred.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    build(parser.parse_args().output.resolve())
