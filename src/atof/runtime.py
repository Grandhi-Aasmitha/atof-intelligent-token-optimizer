"""Per-user managed local runtime. No IDE or provider credentials involved.

The fixed installation root belongs to the local OS account. A manifest never
contains an executable path. Only the installed interpreter can launch this
runtime. A port occupied by an unrelated process is never adopted or killed.
"""
import argparse
import hashlib
from contextlib import contextmanager
from http.client import HTTPException
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
from pathlib import PurePosixPath
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import Request
from . import __version__
from .universal_bridge import opener
from .universal_security import _plain

SCHEMA = "atof-local-runtime/1"
PACKAGE = "atof-intelligent-token-optimizer"
DEFAULT_PORT = 8080

def package_version():
    try:
        return version(PACKAGE)
    except PackageNotFoundError:
        if getattr(sys, "frozen", False):
            return __version__
        raise


def root():
    from .app_paths import runtime_root
    return runtime_root()

def interpreter(directory):
    executable = directory/"ATOF-Runtime.exe"
    if executable.is_file():
        return executable
    return directory/"venv"/("Scripts/python.exe" if os.name=="nt" else "bin/python")

def private(directory):
    directory.mkdir(parents=True,mode=0o700,exist_ok=True)
    st=_plain(directory,directory=True)
    if os.name=="nt":
        for parent in (directory,*directory.parents):
            if getattr(parent.lstat(),"st_file_attributes",0)&0x400:
                raise ValueError("Linked runtime directory")
    elif directory.resolve()!=directory.absolute():
        raise ValueError("Linked runtime directory")
    if os.name!="nt" and (st.st_uid!=os.getuid() or st.st_mode&0o077):
        raise PermissionError("Runtime directory must be private")

def read(directory):
    p=directory/"runtime.json"
    if not p.exists():return None
    _plain(p,directory=False)
    if p.stat().st_size>4096:raise ValueError("Invalid runtime manifest")
    value=json.loads(p.read_text(encoding="utf-8"))
    if (not isinstance(value,dict) or set(value)!={"schema","id","port","autostart"}
        or value["schema"]!=SCHEMA or not isinstance(value["id"],str)
        or not re.fullmatch("[0-9a-f]{32}",value["id"])
        or type(value["port"]) is not int or not 1<=value["port"]<=65535
        or type(value["autostart"]) is not bool):
        raise ValueError("Invalid runtime manifest")
    return value

def write(directory,value):
    fd,path=tempfile.mkstemp(prefix=".runtime-",dir=directory)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as out:
            json.dump(value,out);out.flush();os.fsync(out.fileno())
        os.replace(path,directory/"runtime.json")
    finally:Path(path).unlink(missing_ok=True)

@contextmanager
def lock(directory,name="admin.lock",timeout=25):
    private(directory)
    p=directory/name
    if p.exists():_plain(p,directory=False)
    with open(p,"a+b") as stream:
        if stream.tell()==0:stream.write(b"\0");stream.flush()
        deadline=time.monotonic()+timeout
        while True:
            try:
                stream.seek(0)
                if os.name=="nt":
                    import msvcrt
                    msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic()>=deadline:raise TimeoutError("Runtime operation busy")
                time.sleep(.1)
        try:yield
        finally:
            stream.seek(0)
            if os.name=="nt":msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(stream,fcntl.LOCK_UN)

def bound(port):
    s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    try:
        if os.name=="nt":s.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        else:s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        s.bind(("127.0.0.1",port))
        return s
    except BaseException:s.close();raise

def free(port):
    try:
        with bound(port):return True
    except OSError:return False

def probe(config):
    try:
        url="http://127.0.0.1:"+str(config["port"])+"/v1/runtime/status"
        with opener().open(Request(url),timeout=.7) as response:
            raw=response.read(4097)
        if len(raw)>4096:return False
        value=json.loads(raw)
        return (value.get("schema")==SCHEMA and value.get("id")==config["id"]
                and value.get("port")==config["port"] and value.get("version")==package_version())
    except (OSError,ValueError,AttributeError,HTTPException):return False

def validate_registration(directory):
    config=read(directory)
    if config and not probe(config) and not free(config["port"]):
        raise ValueError("Managed port occupied; stop previous service")
    return config

def _installed_status(config):
    if not config:return None
    try:
        with opener().open(Request("http://127.0.0.1:"+str(config["port"])+"/v1/runtime/status"),timeout=1) as response:
            value=json.loads(response.read(4097))
        if value.get("schema")==SCHEMA and value.get("id")==config["id"] and value.get("port")==config["port"]:
            return value
    except (OSError,ValueError,HTTPException,AttributeError):pass
    return None

def register(directory,port=DEFAULT_PORT,*,allow_alternate=False):
    from .app_paths import migrate_legacy
    migrate_legacy()
    if type(port) is not int or not 1<=port<=65535:raise ValueError("Invalid port")
    with lock(directory):
        old=read(directory)
        if old:
            if port!=old["port"]:raise ValueError("Existing managed port is fixed; preserve registered Copilot clients")
            if not probe(old) and not free(port):raise ValueError("Managed port occupied; stop previous service")
            value={**old,"autostart":True}
        else:
            if not free(port):
                if not allow_alternate:raise ValueError("Port occupied; stop previous listener or explicitly allow alternate port")
                port=next((p for p in range(port+1,min(port+11,65536)) if free(p)),None)
                if port is None:raise ValueError("No available alternate port")
            value={"schema":SCHEMA,"id":secrets.token_hex(16),"port":port,"autostart":True}
        write(directory,value)
        return value

def launch(directory,config):
    env=os.environ.copy()
    # Managed installations share the standard per-user stores even if an IDE
    # inherits developer-test DB overrides or a Python search path.
    for key in ("ATOF_CONTROL_DB","ATOF_ANALYTICS_DB","ATOF_MCP_SMOKE_TEST","PYTHONPATH","PYTHONHOME"):
        env.pop(key,None)
    env["ATOF_ANALYTICS_ENABLED"]="1"
    kwargs={"stdin":subprocess.DEVNULL,"stdout":subprocess.DEVNULL,"stderr":subprocess.DEVNULL,
            "cwd":str(directory),"env":env,"close_fds":True}
    if os.name=="nt":
        kwargs["creationflags"]=subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.DETACHED_PROCESS
    else:kwargs["start_new_session"]=True
    executable=interpreter(directory)
    if executable.name.lower()=="atof-runtime.exe":
        command=[str(executable),"serve"]
    else:
        command=[str(executable),"-I","-m","atof.runtime","serve"]
    return subprocess.Popen(command,**kwargs)

def ensure(directory,*,resume=False):
    with lock(directory):
        config=read(directory)
        if config is None:raise ValueError("Install the managed runtime first")
        if resume and not config["autostart"]:
            config={**config,"autostart":True};write(directory,config)
        if not config["autostart"]:raise ValueError("Runtime suspended; run start to resume")
        if probe(config):return config
        if not free(config["port"]):raise ValueError("Managed port occupied by an unknown or incompatible service")
        child=launch(directory,config)
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            if probe(config):return config
            if child.poll() is not None:break
            time.sleep(.15)
        # Only this newly spawned child may be terminated, not a PID read from disk.
        if child.poll() is None:
            child.terminate()
            try:child.wait(timeout=3)
            except subprocess.TimeoutExpired:child.kill();child.wait()
        raise RuntimeError("Managed runtime did not become ready")

def stop(directory,*,unregister=False):
    with lock(directory):
        config=read(directory)
        if config is None:return
        write(directory,{**config,"autostart":False})
        deadline=time.monotonic()+18
        # The server holds the service lock until graceful exit, even while
        # its listener is shutting down. Never terminate an arbitrary PID.
        remaining=max(0,deadline-time.monotonic())
        with lock(directory,"service.lock",timeout=remaining):
            if unregister:(directory/"runtime.json").unlink()
        return

def _publisher_policy():
    """Return enterprise-approved signer thumbprints from machine policy."""
    if os.name != "nt": raise ValueError("Runtime provisioning is supported only on Windows")
    import winreg
    key = r"Software\Policies\ATOF"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as policy:
            value, _ = winreg.QueryValueEx(policy, "ApprovedRuntimePublisherThumbprints")
    except OSError as exc:
        raise ValueError("ATOF runtime publisher trust is not configured by your organization") from exc
    values = value if isinstance(value, (list, tuple)) else str(value).replace(",", ";").split(";")
    approved = {re.sub(r"\s", "", str(item)).upper() for item in values}
    approved.discard("")
    if not approved or any(not re.fullmatch(r"[0-9A-F]{40}", item) for item in approved):
        raise ValueError("ATOF runtime publisher policy is invalid; contact your administrator")
    return approved

def _verify_publisher(executable, manifest, *, policy_reader=_publisher_policy, signature_reader=None, system=None):
    if system is None: system=("windows","x64") if os.name=="nt" else ("unsupported","unsupported")
    if tuple(system)!=("windows","x64"): raise ValueError("Runtime provisioning is supported only on Windows x64")
    approved = policy_reader()
    if signature_reader is None:
        script = "$s=Get-AuthenticodeSignature -LiteralPath $args[0]; [pscustomobject]@{status=$s.Status.ToString();thumbprint=$s.SignerCertificate.Thumbprint}|ConvertTo-Json -Compress"
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script, str(executable)],
                                capture_output=True, text=True, timeout=15, check=False)
        if result.returncode: raise ValueError("Could not verify the runtime publisher signature")
        try: signature = json.loads(result.stdout)
        except json.JSONDecodeError as exc: raise ValueError("Could not verify the runtime publisher signature") from exc
    else: signature = signature_reader(executable)
    thumb = re.sub(r"\s", "", str(signature.get("thumbprint") or "")).upper()
    if signature.get("status") != "Valid" or not re.fullmatch(r"[0-9A-F]{40}", thumb):
        raise ValueError("Runtime Authenticode signature is not valid")
    if thumb not in approved or thumb != re.sub(r"\s", "", str(manifest.get("publisher_thumbprint") or "")).upper():
        raise ValueError("Runtime publisher is not approved by organizational policy")
    return thumb

def validate_bundle(bundle, *, system=None, policy_reader=_publisher_policy, signature_reader=None):
    """Validate every bundled byte and enterprise signer before execution/copy."""
    bundle=Path(bundle).absolute()
    if system is None: system=("windows", "x64") if os.name=="nt" else ("unsupported", "unsupported")
    if tuple(system)!=("windows", "x64"): raise ValueError("Runtime bundle requires Windows x64")
    manifest_path=bundle/"runtime-manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink() or manifest_path.stat().st_size>65536:
        raise ValueError("Runtime distribution manifest is missing or unsafe")
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    if (manifest.get("schema")!="atof-runtime-distribution/1" or manifest.get("operating_system")!="windows"
        or manifest.get("architecture")!="x64" or not re.fullmatch(r"\d+\.\d+\.\d+",str(manifest.get("runtime_version","")))):
        raise ValueError("Runtime distribution manifest has incompatible platform or version")
    files=manifest.get("files")
    if not isinstance(files,dict) or "ATOF-Runtime.exe" not in files or len(files)>1000:
        raise ValueError("Runtime distribution manifest has an invalid file list")
    listed=set()
    for relative, expected in files.items():
        if not isinstance(relative,str) or not isinstance(expected,dict):
            raise ValueError("Runtime distribution contains invalid file metadata")
        rel=PurePosixPath(relative)
        if not relative or rel.is_absolute() or ":" in relative or ".." in rel.parts or "\\" in relative or "." in rel.parts:
            raise ValueError("Runtime distribution contains an unsafe path")
        target=bundle/Path(*rel.parts)
        if target.is_symlink() or not target.is_file() or target.resolve()!=target.absolute():
            raise ValueError("Runtime distribution contains a missing or linked file")
        if target.stat().st_size!=expected.get("size") or not re.fullmatch(r"[0-9a-f]{64}",str(expected.get("sha256",""))):
            raise ValueError("Runtime distribution file metadata is invalid")
        if hashlib.sha256(target.read_bytes()).hexdigest()!=expected["sha256"]:
            raise ValueError("Runtime distribution checksum failed: "+relative)
        listed.add(relative)
    actual={p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file() and p.name!="runtime-manifest.json"}
    if actual!=listed: raise ValueError("Runtime distribution has unmanifested or missing files")
    _verify_publisher(bundle/"ATOF-Runtime.exe",manifest,policy_reader=policy_reader,signature_reader=signature_reader,system=system)
    if manifest.get("production_status")!="APPROVED":
        raise ValueError("This runtime package is not approved for production execution")
    return manifest

def provision(bundle, directory=None, *, validator=validate_bundle):
    """Install a trusted bundle transactionally, preserving runtime identity."""
    directory=Path(directory or root()).absolute(); bundle=Path(bundle).absolute()
    private(directory)
    # Serialize IDEs using the same per-user lock; admin.lock excludes service
    # startup while files are swapped, and rollback restores the prior bytes.
    with lock(directory,"provision.lock"):
        manifest=validator(bundle)
        current=read(directory)
        marker=directory/"python-runtime-approval.json"
        if marker.exists() and json.loads(marker.read_text(encoding="utf-8")).get("schema")=="atof-embedded-install/1":
            raise ValueError("Embedded runtime requires separate approved maintenance")
        version_file=directory/"runtime-distribution.json"
        previous_version=json.loads(version_file.read_text()) if version_file.is_file() else None
        incomplete=current is not None and not interpreter(directory).is_file()
        old_status=_installed_status(current) if current and not previous_version else None
        old_version=(previous_version.get("runtime_version") if previous_version else old_status.get("version") if old_status else None)
        if current and not old_version and not incomplete:raise ValueError("Cannot verify installed runtime version; start it before attempting an update")
        if old_version and tuple(map(int,manifest["runtime_version"].split("."))) < tuple(map(int,old_version.split("."))):
            raise ValueError("Runtime downgrade refused")
        was_running=bool(current and not incomplete and (probe(current) or old_status))
        files=manifest["files"]
        same_files=bool(previous_version and previous_version.get("runtime_version")==manifest["runtime_version"] and current)
        if same_files:
            for relative,metadata in files.items():
                target=directory/relative
                if not target.is_file() or target.stat().st_size!=metadata["size"] or hashlib.sha256(target.read_bytes()).hexdigest()!=metadata["sha256"]:
                    same_files=False;break
        if same_files:
            ready=ensure(directory) if current["autostart"] else current
            return {"installed":True,"config":ready,"running":bool(ready and probe(ready)),"version":manifest["runtime_version"]}
        staging=Path(tempfile.mkdtemp(prefix=".provision-",dir=directory))
        backup=Path(tempfile.mkdtemp(prefix=".rollback-",dir=directory))
        swapped=False
        try:
            for relative in files:
                target=staging/relative;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(bundle/relative,target)
            if current: stop(directory)
            with lock(directory):
                swapped=True
                for relative in files:
                    target=directory/relative; target.parent.mkdir(parents=True,exist_ok=True)
                    if target.exists():
                        old=backup/relative;old.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,old)
                    os.replace(staging/relative,target)
                write(directory,current or {"schema":SCHEMA,"id":secrets.token_hex(16),"port":DEFAULT_PORT,"autostart":True})
                (directory/"runtime-distribution.json").write_text(json.dumps({"schema":"atof-runtime-installed/1","runtime_version":manifest["runtime_version"]}),encoding="utf-8")
            if current is None:
                register(directory,DEFAULT_PORT,allow_alternate=True)
            result=read(directory)
            if result and result["autostart"]:
                result=ensure(directory)
                if not probe(result):raise RuntimeError("Provisioned runtime health check failed")
            return {"installed":True,"config":result,"running":bool(result and probe(result)),"version":manifest["runtime_version"]}
        except BaseException:
            # A startup failure after replacement is rolled back under lock.
            if swapped:
                with lock(directory):
                    for relative in files:
                        target=directory/relative;old=backup/relative
                        if old.exists():os.replace(old,target)
                        elif target.exists():target.unlink()
                    if current:write(directory,current)
                    else:(directory/"runtime.json").unlink(missing_ok=True)
                    if previous_version:version_file.write_text(json.dumps(previous_version),encoding="utf-8")
                    else:version_file.unlink(missing_ok=True)
            if was_running and current:
                try:ensure(directory)
                except Exception:pass
            raise
        finally:
            shutil.rmtree(staging,ignore_errors=True);shutil.rmtree(backup,ignore_errors=True)

def serve(directory):
    with lock(directory,"service.lock",timeout=1):
        config=read(directory)
        if not config or not config["autostart"]:raise ValueError("Runtime suspended")
        from .universal import combined_app, local
        from fastapi import Request
        import uvicorn
        app=combined_app()
        @app.get("/v1/runtime/status")
        def runtime_status(request:Request):
            local(request)
            return {"schema":SCHEMA,"id":config["id"],"port":config["port"],"version":package_version()}
        server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=config["port"],
                              access_log=False,proxy_headers=False,timeout_graceful_shutdown=5))
        finished=threading.Event()
        def watch():
            while not finished.wait(.35):
                try:
                    current=read(directory)
                    if current!=config:server.should_exit=True;return
                except (OSError,ValueError):server.should_exit=True;return
        thread=threading.Thread(target=watch,daemon=True);thread.start()
        try:
            with bound(config["port"]) as sock:
                server.run(sockets=[sock])
        finally:finished.set();thread.join(timeout=1)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    r=sub.add_parser("register");r.add_argument("--port",type=int);r.add_argument("--allow-alternate",action="store_true")
    provision_parser=sub.add_parser("provision");provision_parser.add_argument("--bundle",required=True)
    for name in ("ensure","start","stop","unregister","status","serve","validate"):sub.add_parser(name)
    sub.add_parser("verify",help="Run isolated offline Phase 13 verification")
    a=p.parse_args(argv)
    try:
        directory=root()
        if a.command=="verify":
            from .phase13_verify import main as verify_main
            return verify_main([])
        # Do not register or launch from an untrusted workspace interpreter.
        if a.command!="provision" and Path(sys.executable).absolute()!=interpreter(directory).absolute():
            raise ValueError("Use the installed managed runtime interpreter")
        private(directory)
        if a.command not in ("provision", "status", "validate", "serve"):
            from .app_paths import retire_duplicate_registration
            retire_duplicate_registration(directory)
        if a.command=="provision":result=provision(a.bundle,directory)
        elif a.command=="register":
            old=read(directory)
            result=register(directory,a.port if a.port is not None else old["port"] if old else DEFAULT_PORT,
                            allow_alternate=a.allow_alternate)
        elif a.command=="validate":result=validate_registration(directory)
        elif a.command in ("start","ensure"):result=ensure(directory,resume=a.command=="start")
        elif a.command in ("stop","unregister"):stop(directory,unregister=a.command=="unregister");result=read(directory)
        elif a.command=="serve":serve(directory);return 0
        else:result=read(directory)
        print(json.dumps({"installed":result is not None,"config":result,
                          "running":bool(result and probe(result))}))
        return 0
    except (OSError,ValueError,RuntimeError) as exc:
        print("ATOF runtime operation failed: "+str(exc),file=sys.stderr)
        return 1

if __name__=="__main__":raise SystemExit(main())
