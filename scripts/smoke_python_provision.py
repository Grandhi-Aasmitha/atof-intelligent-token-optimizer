"""Exercise the Windows Python bootstrap with isolated data and test-only policy fixtures.

No machine registry or execution policy is modified. This is not organization
approval or a test of the actual IDE host policy preflight.
"""
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from urllib.request import urlopen


def main(bundle):
    bundle = bundle.resolve()
    spec = importlib.util.spec_from_file_location("bootstrap", bundle / "bootstrap.py")
    bootstrap = importlib.util.module_from_spec(spec)
    # The bundle is an exact file inventory; test imports must not write pyc files into it.
    sys.dont_write_bytecode = True
    spec.loader.exec_module(bootstrap)
    policy = {
        "ApprovedPythonExecutable": sys.executable,
        "ApprovedPythonExecutableSha256": bootstrap.digest(Path(sys.executable)),
        "ApprovedPythonBundleSha256": bootstrap.digest(bundle / "python-manifest.json"),
    }
    with tempfile.TemporaryDirectory(prefix="atof-python-acceptance-") as temporary:
        base = Path(temporary).resolve()
        home = base / "home"
        local = base / "local"
        home.mkdir()
        local.mkdir()
        root = local / "ATOF" / "runtime"
        root.mkdir(parents=True)
        os.environ.update(USERPROFILE=str(home), HOME=str(home), LOCALAPPDATA=str(local))
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        config = {"schema": "atof-local-runtime/1", "id": "a" * 32, "port": port, "autostart": True}
        (root / "runtime.json").write_text(json.dumps(config), encoding="utf-8")
        python = root / "venv" / "Scripts" / "python.exe"
        try:
            result = bootstrap.provision(bundle, policy_reader=lambda: policy)
            assert result["running"] and result["config"] == config
            assert python.is_file()
            with urlopen(f"http://127.0.0.1:{port}/v1/runtime/status", timeout=10) as response:
                status = json.load(response)
                assert status["id"] == config["id"] and status["version"] == bootstrap.VERSION
            with urlopen(f"http://127.0.0.1:{port}/dashboard", timeout=10) as response:
                assert response.status == 200
            second = bootstrap.provision(bundle, policy_reader=lambda: policy)
            assert second["running"] and second["config"] == config
            print("PASS: Windows offline Python setup, incomplete registration repair, health, dashboard, reuse.")
            print("Scope: controlled policy fixture; live organizational approval and IDE acceptance NOT_TESTED.")
        finally:
            if python.is_file():
                subprocess.run([str(python), "-I", "-m", "atof.runtime", "stop"],
                               timeout=60, check=False, capture_output=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
