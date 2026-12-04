"""Opt-in repository instructions for normal Copilot Agent tool selection.

No private JetBrains APIs, prompt interception or provider credentials.
Only the trusted local user's explicitly confirmed project is modified.
"""
import argparse
import json
import os
from pathlib import Path
import stat
import tempfile
from .universal_onboard import discover, inspect_registration
from .universal_security import _plain, _identity

START=b"<!-- ATOF:copilot-retrieval:v1:start -->"
END=b"<!-- ATOF:copilot-retrieval:v1:end -->"
BLOCK=b"\n\n"+START+b"""
For read-only explanations, dependency questions, saved error/test logs or diff reviews with known project-relative paths, prefer the approved atof-universal MCP tool atof_read_context before reading raw evidence. Pass the actual task, exact paths and appropriate kind (source, error_output, test_output or diff), not file contents. If the tool is disabled, unavailable, outside its approved scope, or returns insufficient evidence, use normal authorized IDE tools. Do not read the same raw file again merely to duplicate sufficient evidence. For edits, exact reproduction or incomplete evidence, use normal tools as needed. Follow all existing project instructions and Copilot approvals; never bypass permissions.
"""+END+b"\n"
LIMIT=128_000

def target(workspace,create=False):
    root=Path(workspace).expanduser().absolute()
    if root.resolve(strict=True)!=root or root==root.parent or root==Path.home().resolve():
        raise ValueError("Select a specific unlinked project")
    root_id=_identity(_plain(root,directory=True))
    folder=root/".github"
    if not folder.exists() and not folder.is_symlink():
        if not create:return root,root_id,folder/"copilot-instructions.md"
        folder.mkdir()
    _plain(folder,directory=True)
    if folder.resolve()!=folder:raise ValueError("Linked instructions directory")
    return root,root_id,folder/"copilot-instructions.md"

def read(path):
    if not path.exists() and not path.is_symlink():return None
    st=_plain(path,directory=False)
    if st.st_size>LIMIT:raise ValueError("Instructions exceed limit")
    raw=path.read_bytes()
    if len(raw)>LIMIT or b"\0" in raw:raise ValueError("Invalid instructions")
    raw.decode("utf-8-sig",errors="strict")
    return raw

def state(raw):
    if raw is None or (START not in raw and END not in raw):return "missing"
    if raw.endswith(BLOCK) and raw.count(START)==1 and raw.count(END)==1:return "configured"
    return "conflict"

def write(root,root_id,path,original,updated):
    # Recheck directory identity and exact bytes before writing; trusted local OS boundary.
    if _identity(_plain(root,directory=True))!=root_id:raise ValueError("Workspace changed")
    folder_id=_identity(_plain(path.parent,directory=True))
    if read(path)!=original:raise ValueError("Instructions changed")
    if len(updated)>LIMIT:raise ValueError("Instructions exceed limit")
    if original is None:
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        try:
            with os.fdopen(fd,"wb") as out:out.write(updated);out.flush();os.fsync(out.fileno())
        except BaseException:
            path.unlink(missing_ok=True);raise
        return
    fd,tmp=tempfile.mkstemp(prefix=".atof-instructions-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as out:
            if os.name!="nt":os.fchmod(out.fileno(),stat.S_IMODE(_plain(path,directory=False).st_mode))
            out.write(updated);out.flush();os.fsync(out.fileno())
        if (_identity(_plain(root,directory=True))!=root_id or
            _identity(_plain(path.parent,directory=True))!=folder_id or read(path)!=original):
            raise ValueError("Instructions changed")
        os.replace(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)

def configure(workspace,mode,*,port=8080,config=None,confirm=False,registry=None,home=None):
    if mode not in ("inspect","enable","disable"):raise ValueError("Invalid operation")
    if mode!="inspect" and not confirm:raise ValueError("Explicit consent required")
    root,identity,path=target(workspace)
    original=read(path)
    current=state(original)
    if mode=="inspect":return {"state":current}
    if current=="conflict":raise ValueError("Modified ATOF instructions; review manually")
    if mode=="enable":
        if config is None:
            result=discover("intellij",root,home)
            if result["state"]!="found":raise ValueError("Connect Copilot first")
            config=result["config"]
        info=inspect_registration("intellij",root,port,config,registry=registry,home=home)
        if info["state"]!="registered":raise ValueError("Exact project registration required")
        if current=="configured":return {"state":current,"client_id":info["client_id"]}
        root,identity,path=target(root,create=True)
        if read(path)!=original:raise ValueError("Instructions changed")
        write(root,identity,path,original,(original or b"")+BLOCK)
        return {"state":"configured","client_id":info["client_id"]}
    if current=="missing":return {"state":"missing"}
    write(root,identity,path,original,original[:-len(BLOCK)])
    return {"state":"missing"}

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace",required=True)
    parser.add_argument("--mode",choices=["inspect","enable","disable"],required=True)
    parser.add_argument("--config")
    parser.add_argument("--port",type=int,default=8080)
    parser.add_argument("--confirm",action="store_true")
    args=parser.parse_args(argv)
    try:
        print(json.dumps(configure(args.workspace,args.mode,port=args.port,config=args.config,confirm=args.confirm)))
        return 0
    except Exception:
        print(json.dumps({"state":"unavailable"}))
        return 1

if __name__=="__main__":raise SystemExit(main())
