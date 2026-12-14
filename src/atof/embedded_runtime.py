"""Separate, policy-approved embedded Python deployment. Fresh install only.

The bundle contains a relocatable CPython distribution, not a system venv.
The historical venv/Scripts layout is retained for existing IDE/MCP adapters.
Never replace an existing runtime or fall back from a denied deployment.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
import tempfile

SCHEMA="atof-embedded-python/1"
APPROVAL="atof-embedded-install/1"
HEX=re.compile(r"[0-9a-f]{64}")
MARKERS=("runtime.json","ATOF-Runtime.exe","runtime-distribution.json","python-runtime-approval.json","venv")
REQUIRED={"venv/Scripts/python.exe","venv/Scripts/python314.dll","venv/Scripts/python314.zip",
          "venv/Scripts/python314._pth","venv/Lib/site-packages/atof/runtime.py",
          "venv/Lib/site-packages/atof/embedded_runtime.py"}

def digest(path):
    with path.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()

def plain(path, directory=False):
    p=Path(path).absolute()
    for part in (p,*p.parents):
        s=part.lstat()
        if stat.S_ISLNK(s.st_mode) or getattr(s,"st_file_attributes",0)&0x400:
            raise ValueError("Linked embedded runtime path")
    s=p.lstat()
    if directory and not stat.S_ISDIR(s.st_mode) or not directory and (not stat.S_ISREG(s.st_mode) or s.st_nlink!=1):
        raise ValueError("Unsafe embedded runtime file")
    return p

def policy_digest():
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"Software\Policies\ATOF",0,
                        winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as key:
        value=winreg.QueryValueEx(key,"ApprovedEmbeddedBundleSha256")[0]
    if not isinstance(value,str) or not HEX.fullmatch(value.lower()):
        raise ValueError("Embedded runtime approval missing")
    return value.lower()

def verify_bundle(bundle,expected):
    bundle=plain(bundle,True)
    target=plain(bundle/"embedded-manifest.json")
    if not isinstance(expected,str) or not HEX.fullmatch(expected) or target.stat().st_size>4*1024*1024 or digest(target)!=expected:
        raise ValueError("Embedded runtime manifest is not approved")
    m=json.loads(target.read_text(encoding="utf-8"))
    from .runtime import package_version
    if (m.get("schema")!=SCHEMA or m.get("architecture")!="windows-x64"
            or m.get("python")!="3.14.11" or m.get("runtime_version")!=package_version()):
        raise ValueError("Incompatible embedded Python bundle")
    entries=m.get("files")
    if not isinstance(entries,dict) or not REQUIRED.issubset(entries) or not 1<=len(entries)<=10000:
        raise ValueError("Incomplete embedded runtime")
    total=0
    for name,meta in entries.items():
        p=PurePosixPath(name)
        if (not name.startswith("venv/") or p.as_posix()!=name or any(x in (".","..") for x in p.parts)
                or "\\" in name or ":" in name or not isinstance(meta,dict)):
            raise ValueError("Unsafe embedded runtime inventory")
        file=plain(bundle/name)
        size=file.stat().st_size;total+=size
        if total>512*1024*1024 or size!=meta.get("size") or digest(file)!=meta.get("sha256"):
            raise ValueError("Embedded runtime integrity failed")
    actual=set()
    for file in bundle.rglob("*"):
        plain(file,file.is_dir())
        if file.is_file() and file!=target:actual.add(file.relative_to(bundle).as_posix())
    if actual!=set(entries):raise ValueError("Unexpected embedded runtime files")
    return m

def occupied(root):
    # lstat distinguishes absent from broken links and access failures.
    for name in MARKERS:
        try:(root/name).lstat()
        except FileNotFoundError:continue
        return True
    return False

def provision(bundle, *, policy_reader=policy_digest):
    if os.name!="nt" or sys.version_info[:2]!=(3,14):
        raise ValueError("Windows x64 embedded CPython required")
    from . import runtime
    from .app_paths import data_root,legacy_root
    bundle=Path(bundle).absolute()
    if Path(sys.executable).absolute()!=bundle/"venv/Scripts/python.exe":
        raise ValueError("Use the approved bundled interpreter")
    expected=policy_reader()
    manifest=verify_bundle(bundle,expected)
    root=data_root()/"runtime";old=legacy_root()/"runtime"
    runtime.private(root)
    with runtime.lock(root,"provision.lock",timeout=120):
        if occupied(root) or (old!=root and occupied(old)):
            raise ValueError("Existing runtime requires approved maintenance; no replacement attempted")
        stage=Path(tempfile.mkdtemp(prefix=".embedded-stage-",dir=root))
        committed=False;registered=False
        try:
            shutil.copytree(bundle/"venv",stage/"venv")
            shutil.copyfile(bundle/"embedded-manifest.json",stage/"embedded-manifest.json")
            verify_bundle(stage,expected)
            if policy_reader()!=expected:raise ValueError("Embedded approval changed")
            # Atomic same-volume rename. Keep the original runtime identity
            # contract. This initial implementation never upgrades an install.
            (stage/"venv").rename(root/"venv")
            committed=True
            marker=root/"python-runtime-approval.json"
            with marker.open("x",encoding="utf-8") as stream:
                json.dump({"schema":APPROVAL,"bundle_sha256":expected,
                           "version":manifest["runtime_version"],"python":manifest["python"]},stream)
            shutil.copyfile(stage/"embedded-manifest.json",root/"venv/embedded-manifest.json")
            runtime.register(root,allow_alternate=True)
            registered=True
            config=runtime.ensure(root)
            if not runtime.probe(config):raise RuntimeError("Embedded runtime startup failed")
            return {"installed":True,"config":config,"running":True,"embedded":True}
        except BaseException:
            if registered or runtime.read(root):
                # Do not delete files if the new process cannot stop safely.
                runtime.stop(root,unregister=True)
            if committed:
                (root/"python-runtime-approval.json").unlink(missing_ok=True)
                shutil.rmtree(root/"venv")
            raise
        finally:shutil.rmtree(stage,ignore_errors=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle",type=Path,required=True)
    args=parser.parse_args()
    try:
        print(json.dumps(provision(args.bundle)))
        return 0
    except (OSError,ValueError,RuntimeError) as error:
        print("Embedded runtime setup blocked: "+str(error),file=sys.stderr)
        return 1

if __name__=="__main__":raise SystemExit(main())
