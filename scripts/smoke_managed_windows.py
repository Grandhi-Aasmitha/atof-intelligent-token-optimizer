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
        env={**os.environ,"USERPROFILE":str(home),"HOME":str(home)}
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
