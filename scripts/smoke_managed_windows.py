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
        env={**os.environ,"USERPROFILE":str(home),"HOME":str(home),"LOCALAPPDATA":str(local),"ATOF_ANALYTICS_ENABLED":"1"}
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
            # Real installed Python hook and local service, no AI model call.
            from urllib.request import Request
            origin=f"http://127.0.0.1:{port}"
            project=base/"project";project.mkdir()
            project2=base/"project2";project2.mkdir()
            prompt=("Could you please explain how the application validates customer orders and identifies invalid quantities, "
                    "and preserve the existing calculation behavior without modifying any files.")
            def set_policy(value):
                with urlopen(Request(origin+"/v1/control/enabled",data=json.dumps({"enabled":value}).encode(),
                            headers={"Content-Type":"application/json","X-ATOF-Control":"1"},method="PUT"),timeout=5) as r:
                    assert json.load(r)["settings"]["enabled"] is value
            def hook(workspace):
                args=[str(python),"-I","-m","atof.native_hook","userPromptTransformed"]
                result=subprocess.run(args,input=json.dumps({"sessionId":"fixture","cwd":str(workspace),
                                    "prompt":prompt,"transformedPrompt":prompt}),capture_output=True,text=True,
                                    env={**env,"ATOF_NATIVE_MANAGED":"1","ATOF_NATIVE_WORKSPACE":str(workspace),
                                         "ATOF_NATIVE_ORIGIN":origin},timeout=20,check=True)
                return json.loads(result.stdout)
            set_policy(True)
            for project_root in (project,project2):
                assert hook(project_root)=={"modifiedTransformedPrompt":prompt[len("Could you please "):]}
            with urlopen(origin+"/v1/analytics/history",timeout=5) as r:
                import hashlib
                expected={hashlib.sha256(os.path.normcase(str(p)).encode()).hexdigest() for p in (project,project2)}
                rows=json.load(r)["records"]
                assert expected.issubset({row.get("native_workspace_ref") for row in rows})
            set_policy(False)
            assert hook(project)=={}
            set_policy(True)
            print("PASS: installed managed Python hook ON/OFF, exact user-span replacement, independent workspace attribution.")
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
            # Reproduce the exact old-wheel interpreter error, not just a
            # duplicate seen by the corrected discovery code.
            command("stop_atof.cmd")
            old_config=state()["config"]
            (current/"runtime.json").write_text(json.dumps(old_config),encoding="utf-8")
            app_paths=python.parent.parent/"Lib/site-packages/atof/app_paths.py"
            with app_paths.open("a",encoding="utf-8") as stream:
                stream.write("\n# Test-only old discovery behavior\ndef runtime_root():\n    return data_root() / 'runtime'\n")
            rejected=runtime("status",check=False)
            assert rejected.returncode!=0 and "Use the installed managed runtime interpreter" in rejected.stderr
            # No --port argument: keep the existing non-default registration.
            command("install_atof.cmd")
            assert state()==first
            assert not (current/"runtime.json").exists()
            assert len(list(current.glob("runtime.json.migration-backup-*")))==2
            print("PASS: reproduced old interpreter guard; offline Core maintenance repaired engine and retained registered identity/port.")
            command("uninstall_atof.cmd")
            assert state()=={"installed":False,"config":None,"running":False}
            print("Managed Windows lifecycle passed: offline install, health, concurrent reuse, suspend, resume, unregister.")
        finally:
            if python.exists():runtime("unregister",check=False)

if __name__=="__main__":main(Path(sys.argv[1]).resolve())
