"""Run the actual offline Windows bundle in an isolated temporary user home."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import zipfile
from urllib.request import urlopen

def main(bundle):
    if os.name!="nt":raise RuntimeError("Windows runner required")
    with tempfile.TemporaryDirectory(prefix="atof-managed-smoke-") as temp:
        base=Path(temp).resolve();home=base/"home";home.mkdir()
        extracted=base/"bundle";extracted.mkdir()
        with zipfile.ZipFile(bundle) as archive:archive.extractall(extracted)
        local=base/"local";local.mkdir()
        env={**os.environ,"USERPROFILE":str(home),"HOME":str(home),"LOCALAPPDATA":str(local)}
        with socket.socket() as s:
            s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        python=home/".atof/runtime/venv/Scripts/python.exe"
        def command(name,*args,check=True):
            # All paths are runner-generated and arguments are fixed or numeric.
            return subprocess.run([str(extracted/name),*args],cwd=extracted,env=env,
                                  check=check,timeout=180)
        def runtime(name,check=True):
            return subprocess.run([str(python),"-I","-m","atof.runtime",name],
                                  cwd=base,env=env,check=check,timeout=60,
                                  capture_output=True,text=True)
        def state():
            return json.loads(runtime("status").stdout)
        try:
            command("install_atof.cmd","--port",str(port))
            first=state()
            assert first["running"] and first["config"]["port"]==port
            with urlopen(f"http://127.0.0.1:{port}/v1/universal/status",timeout=5) as r:
                assert isinstance(json.load(r)["clients"],list)
            current=local/"ATOF/runtime";current.mkdir(parents=True,exist_ok=True)
            assert not (current/"runtime.json").exists(), "Migration must not copy only the manifest"
            (current/"runtime.json").write_text(json.dumps(first["config"]),encoding="utf-8")
            assert state()==first
            assert json.loads(runtime("ensure").stdout)==first
            assert not (current/"runtime.json").exists()
            assert len(list(current.glob("runtime.json.migration-backup-*")))==1
            # Concurrent IDE-like callers must all reuse the existing service.
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=3) as pool:
                results=list(pool.map(lambda _:json.loads(runtime("ensure").stdout),range(3)))
            assert all(x["running"] and x["config"]==first["config"] for x in results)
            command("stop_atof.cmd")
            stopped=state()
            assert not stopped["running"] and not stopped["config"]["autostart"]
            assert runtime("ensure",check=False).returncode!=0
            command("run_atof.cmd")
            assert state()==first
            command("uninstall_atof.cmd")
            assert state()=={"installed":False,"config":None,"running":False}
            print("Managed Windows lifecycle passed: offline install, health, concurrent reuse, suspend, resume, unregister.")
        finally:
            if python.exists():runtime("unregister",check=False)

if __name__=="__main__":main(Path(sys.argv[1]).resolve())
