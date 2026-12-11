"""Per-user managed local runtime. No IDE or provider credentials involved.

The fixed installation root belongs to the local OS account. A manifest never
contains an executable path. Only the installed interpreter can launch this
runtime. A port occupied by an unrelated process is never adopted or killed.
"""
import argparse
from contextlib import contextmanager
from http.client import HTTPException
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import re
import secrets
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
    diagnostics=env.get("ATOF_RUNTIME_STARTUP_DIAGNOSTICS")=="1"
    kwargs={"stdin":subprocess.DEVNULL,"stdout":None if diagnostics else subprocess.DEVNULL,
            "stderr":None if diagnostics else subprocess.DEVNULL,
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
        raise RuntimeError(f"Managed runtime did not become ready (child exit code: {child.poll()})")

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
    for name in ("ensure","start","stop","unregister","status","serve","validate"):sub.add_parser(name)
    sub.add_parser("verify",help="Run isolated offline Phase 13 verification")
    a=p.parse_args(argv);directory=root()
    try:
        if a.command=="verify":
            from .phase13_verify import main as verify_main
            return verify_main([])
        # Do not register or launch from an untrusted workspace interpreter.
        if Path(sys.executable).absolute()!=interpreter(directory).absolute():
            raise ValueError("Use the installed managed runtime interpreter")
        private(directory)
        if a.command=="register":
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
