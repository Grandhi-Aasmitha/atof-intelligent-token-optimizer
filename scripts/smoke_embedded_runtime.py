"""Isolated Windows lifecycle fixture; no host-agent calls or real policy changes."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

def main(bundle):
    bundle=bundle.resolve()
    executable=bundle/"venv/Scripts/python.exe"
    expected=hashlib.sha256((bundle/"embedded-manifest.json").read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix="atof-embedded-smoke-") as tmp:
        base=Path(tmp);home=base/"home";home.mkdir();local=base/"local";local.mkdir()
        env={**os.environ,"USERPROFILE":str(home),"HOME":str(home),"LOCALAPPDATA":str(local),
             "PATH":str(Path(os.environ["WINDIR"])/"System32")}
        installed=local/"ATOF/runtime/venv/Scripts/python.exe"
        def run(exe,*args,check=True):
            return subprocess.run([str(exe),"-B","-I",*args],env=env,cwd=base,
                                  capture_output=True,text=True,check=check,timeout=180)
        try:
            # Inject the digest only inside this isolated test process.
            # Production entry point always reads machine policy.
            code=("import json,sys; from atof.embedded_runtime import provision; "
                  "print(json.dumps(provision(sys.argv[1],policy_reader=lambda:sys.argv[2])))")
            result=json.loads(run(executable,"-c",code,str(bundle),expected).stdout)
            assert result["running"] and result["embedded"]
            def status():
                return json.loads(run(installed,"-m","atof.runtime","ensure").stdout)
            with ThreadPoolExecutor(max_workers=2) as pool:
                for observed in pool.map(lambda _:status(),range(2)):
                    assert observed["config"]==result["config"] and observed["running"]
            assert run(executable,"-c",code,str(bundle),expected,check=False).returncode!=0
            assert json.loads(run(installed,"-m","atof.runtime","stop").stdout)["running"] is False
            assert json.loads(run(installed,"-m","atof.runtime","start").stdout)["running"]
            print("PASS: embedded Python offline lifecycle without system Python on PATH; shared identity, concurrent reuse and duplicate install refusal")
        finally:
            if installed.exists():run(installed,"-m","atof.runtime","unregister",check=False)
if __name__=="__main__":main(Path(sys.argv[1]))
