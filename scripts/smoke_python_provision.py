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


    # Reproduce the old manifest-only defect on a separate isolated home.
    with tempfile.TemporaryDirectory(prefix="atof-python-repair-") as temporary:
        base=Path(temporary).resolve();home=base/"home";local=base/"local"
        home.mkdir();local.mkdir()
        root=local/"ATOF/runtime";legacy=home/".atof/runtime"
        root.mkdir(parents=True);legacy.mkdir(parents=True)
        os.environ.update(USERPROFILE=str(home),HOME=str(home),LOCALAPPDATA=str(local))
        with socket.socket() as listener:
            listener.bind(("127.0.0.1",0));port=listener.getsockname()[1]
        config={"schema":"atof-local-runtime/1","id":"b"*32,"port":port,"autostart":True}
        for p in (root,legacy):(p/"runtime.json").write_text(json.dumps(config),encoding="utf-8")
        # A pre-existing broken engine is never executed in the approved repair.
        old_python=legacy/"venv/Scripts/python.exe"
        old_python.parent.mkdir(parents=True);old_python.write_bytes(b"old engine fixture")
        try:
            # Fail once before publication and require rollback to the exact
            # original venv and both manifests, with no approval marker.
            original_call=bootstrap.call
            def fail_build(*args,**kwargs):
                old_python.parent.mkdir(parents=True,exist_ok=True)
                old_python.write_bytes(b"partial fixture")
                raise RuntimeError("injected build failure")
            bootstrap.call=fail_build
            try:
                try:
                    bootstrap.provision(bundle,policy_reader=lambda:policy,repair=True)
                except RuntimeError as e:
                    assert "injected build failure" in str(e)
                else:
                    raise AssertionError("Expected repair rollback")
            finally:
                bootstrap.call=original_call
            assert old_python.read_bytes()==b"old engine fixture"
            assert all(json.loads((p/"runtime.json").read_text())==config for p in (root,legacy))
            assert not (legacy/"python-runtime-approval.json").exists()
            assert not list(legacy.glob("venv-maintenance-backup-*"))
            print("PASS: approved repair failure rolled back before publication.")
            result=bootstrap.provision(bundle,policy_reader=lambda:policy,repair=True)
            assert result["repaired"] and result["config"]==config and not result["running"]
            assert not (root/"runtime.json").exists()
            assert len(list(root.glob("runtime.json.migration-backup-*")))==1
            backups=list(legacy.glob("venv-maintenance-backup-*"))
            assert len(backups)==1 and (backups[0]/"Scripts/python.exe").read_bytes()==b"old engine fixture"
            running=json.loads(bootstrap.call(old_python,"-m","atof.runtime","ensure"))
            assert running["running"] and running["config"]==config
            with urlopen(f"http://127.0.0.1:{port}/health",timeout=10) as response:
                assert json.load(response)["status"]=="ok"
            print("PASS: approved exact-duplicate legacy repair, preserved identity/port, archived old engine, started replacement.")
        finally:
            if (legacy/"python-runtime-approval.json").exists():
                subprocess.run([str(old_python),"-I","-m","atof.runtime","stop"],timeout=60,check=False,capture_output=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
