"""Explicit local onboarding; invoked by the IDE setup wizards.

Writes one credential-free stdio entry to the selected personal Copilot file.
No public endpoint can authorize filesystem access or install a server.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from .universal_security import Registry, _plain, _identity, normalize
from .universal_bridge import save_credential, load_credential, location, service_status

NAME="atof-universal"
LIMIT=1000000

def config_target(ide,config,workspace,home=None):
    home=Path(home or Path.home()).resolve(strict=True)
    workspace=Path(workspace).resolve(strict=True)
    target=Path(config).expanduser()
    if not target.is_absolute() or target.name!=("mcp-config.json" if ide=="vscode" else "mcp.json"):
        raise ValueError("Choose the personal Copilot MCP configuration file")
    if target.resolve()!=target.absolute() or not target.is_relative_to(home) or target.is_relative_to(workspace):
        raise ValueError("Configuration must be personal, unlinked and outside the project")
    if ide=="vscode":
        expected=Path(os.environ.get("COPILOT_HOME") or home/".copilot").expanduser().absolute()/"mcp-config.json"
        if target!=expected:raise ValueError("Choose the Copilot Global configuration")
    elif ide!="intellij" or not target.is_file():
        raise ValueError("Open IntelliJ Copilot Add MCP Tools first and select its existing personal mcp.json")
    # Do not create arbitrary directory trees; only the approved Copilot home.
    if not target.parent.exists():
        if ide!="vscode" or not target.parent.parent.is_dir():raise ValueError("Configuration directory missing")
        target.parent.mkdir(mode=0o700)
    _plain(target.parent,directory=True)
    if target.parent.resolve()!=target.parent:raise ValueError("Linked configuration directory")
    if target.exists():_plain(target,directory=False)
    return target

def snapshot(path):
    if not path.exists():return None,{}
    if _plain(path,directory=False).st_size>LIMIT:raise ValueError("Configuration too large")
    data=path.read_bytes()
    if len(data)>LIMIT:raise ValueError("Configuration too large")
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError("Duplicate JSON key")
            d[k]=v
        return d
    value=json.loads(data.decode("utf-8-sig"),object_pairs_hook=unique)
    if not isinstance(value,dict):raise ValueError("Invalid configuration")
    return data,value

def entry(ide,python,client_id):
    packaged = getattr(sys,"frozen",False) and Path(sys.executable).name.lower()=="atof-runtime.exe"
    result={"command":str(python),"args":(["mcp","--id",client_id] if packaged else ["-I","-m","atof.universal_bridge","--id",client_id])}
    if ide=="vscode":result.update(type="stdio",tools=["atof_status","atof_read_context"])
    return result

def insert(ide,data,python,client_id):
    key="mcpServers" if ide=="vscode" else "servers"
    other="servers" if ide=="vscode" else "mcpServers"
    if other in data:raise ValueError("Wrong MCP configuration format")
    servers=data.setdefault(key,{})
    if not isinstance(servers,dict) or NAME in servers or any(
        str(name).lower().startswith("atof") for name in servers
    ):raise ValueError("Existing ATOF server; review/remove the old entry first")
    servers[NAME]=entry(ide,python,client_id)
    return (json.dumps(data,indent=2,ensure_ascii=False)+"\n").encode("utf-8")

def replace_config(target,original,data):
    # No silent modification of stale JSON or a link. OS account is trusted;
    # close the Copilot configuration editor before this operation.
    if snapshot(target)[0]!=original:raise ValueError("Configuration changed; retry")
    if original is None:
        fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        try:
            with os.fdopen(fd,"wb") as out:out.write(data);out.flush();os.fsync(out.fileno())
        except BaseException:
            target.unlink(missing_ok=True);raise
    else:
        fd,temp=tempfile.mkstemp(prefix=".atof-",dir=target.parent)
        try:
            with os.fdopen(fd,"wb") as out:out.write(data);out.flush();os.fsync(out.fileno())
            if snapshot(target)[0]!=original:raise ValueError("Configuration changed; retry")
            os.replace(temp,target)
        finally:Path(temp).unlink(missing_ok=True)

def discover(ide,workspace,home=None):
    """Read only known personal locations; never crawl projects or read login state."""
    home=Path(home or Path.home()).resolve(strict=True)
    workspace=Path(workspace).resolve(strict=True)
    if ide=="vscode":
        candidates=[Path(os.environ.get("COPILOT_HOME") or home/".copilot").expanduser()/"mcp-config.json"]
    elif ide=="intellij":
        candidates=[home/".config"/"github-copilot"/"intellij"/"mcp.json",
                    home/"Library"/"Application Support"/"github-copilot"/"intellij"/"mcp.json"]
        for key in ("LOCALAPPDATA","XDG_CONFIG_HOME"):
            if os.environ.get(key):
                candidates.append(Path(os.environ[key])/"github-copilot"/"intellij"/"mcp.json")
        candidates.append(home/"AppData"/"Local"/"github-copilot"/"intellij"/"mcp.json")
    else:raise ValueError("Unsupported discovery IDE")
    valid=[]
    for p in dict.fromkeys(candidates):
        if not p.is_absolute() or not p.is_relative_to(home) or p.is_relative_to(workspace) or p.resolve()!=p:
            continue
        if p.exists():
            try:
                _plain(p.parent,directory=True);_plain(p,directory=False)
                _,data=snapshot(p)
                key="mcpServers" if ide=="vscode" else "servers"
                other="servers" if ide=="vscode" else "mcpServers"
                if other in data or not isinstance(data.get(key,{}),dict):continue
            except (OSError,ValueError):continue
            valid.append(str(p))
        elif ide=="vscode":
            # Creation is allowed only after explicit setup consent.
            valid.append(str(p))
    return {"state":"found" if len(valid)==1 else "ambiguous" if valid else "missing",
            "config":valid[0] if len(valid)==1 else None}

def inspect_registration(ide,workspace,port,config,*,registry=None,home=None,status=service_status):
    """Recover an existing exact, authorized registration without changing anything."""
    registry=registry or Registry()
    if not Path(config).exists():return {"state":"not_configured"}
    target=config_target(ide,config,workspace,home)
    _,data=snapshot(target)
    key="mcpServers" if ide=="vscode" else "servers"
    servers=data.get(key,{})
    if not isinstance(servers,dict):return {"state":"conflict"}
    value=servers.get(NAME)
    if value is None:
        return {"state":"conflict" if any(str(k).lower().startswith("atof") for k in servers) else "not_configured"}
    try:
        args=value["args"];client_id=args[-1]
        if not isinstance(client_id,str) or not __import__("re").fullmatch(ide+"-[0-9a-f]{16}",client_id):
            return {"state":"conflict"}
        if value!=entry(ide,sys.executable,client_id):return {"state":"conflict"}
        credential=load_credential(registry,client_id)
        grant=registry.authenticate("Bearer "+credential["token"])
        root=Path(workspace).resolve(strict=True)
        if (not grant or grant.ide!=ide or grant.client_id!=client_id or grant.root!=root
            or grant.root_id!=_identity(_plain(root,directory=True)) or credential["port"]!=port):
            return {"state":"conflict"}
        if not any(c.get("id")==client_id and c.get("ide")==ide for c in status(port)["clients"]):
            return {"state":"conflict"}
        return {"state":"registered","configured":True,"client_id":client_id,"ide":ide,
                "file_count":len(grant.files),"model_consumption_verified":False}
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError):
        return {"state":"conflict"}

def connect(ide,workspace,files,port,config,*,registry=None,home=None,status=service_status):
    registry=registry or Registry()
    target=config_target(ide,config,workspace,home)
    original,old=snapshot(target)
    client_id=ide+"-"+secrets.token_hex(8)
    updated=insert(ide,old,sys.executable,client_id)
    status(port) # Wrong port or old backend: no registration or config writes.
    token=registry.approve(client_id,ide,workspace,files)
    try:
        if not any(c.get("id")==client_id and c.get("ide")==ide for c in status(port)["clients"]):
            raise ValueError("Backend and onboarding must use the same local registry")
        save_credential(registry,client_id,port,token)
        replace_config(target,original,updated)
    except BaseException:
        registry.revoke(client_id)
        try:location(registry,client_id).unlink(missing_ok=True)
        except (OSError,ValueError):pass
        raise
    return {"client_id":client_id,"ide":ide,"configured":True,"model_consumption_verified":False}

def disconnect(ide,workspace,config,*,registry=None,home=None):
    """Remove only the exact ATOF entry created by this installer."""
    registry=registry or Registry()
    root=Path(workspace).resolve(strict=True)
    target=config_target(ide,config,root,home)
    original,data=snapshot(target)
    key="mcpServers" if ide=="vscode" else "servers"
    servers=data.get(key,{})
    if not isinstance(servers,dict):
        raise ValueError("Invalid server configuration")
    value=servers.get(NAME)
    if value is None:
        return {"removed":False,"state":"not_configured"}
    args=value.get("args") if isinstance(value,dict) else None
    client_id=args[-1] if isinstance(args,list) and args else None
    if not isinstance(client_id,str) or not __import__("re").fullmatch(ide+"-[0-9a-f]{16}",client_id):
        raise ValueError("ATOF entry is not recognized")
    current=value==entry(ide,sys.executable,client_id)
    packaged_legacy=False
    if ide=="vscode" and isinstance(value,dict):
        command=value.get("command")
        executable=Path(command) if isinstance(command,str) else Path(".")
        runtime_command=executable.name.lower()=="atof-runtime.exe" and value.get("args")==["mcp","--id",client_id]
        python_command=(executable.name.lower() in ("python","python.exe","python3","python3.exe")
                        and value.get("args")==["-I","-m","atof.universal_bridge","--id",client_id])
        packaged_legacy=(value.get("type")=="stdio" and value.get("tools")==["atof_status","atof_read_context"]
                         and executable.is_absolute() and (runtime_command or python_command))
    if not current and not packaged_legacy:
        raise ValueError("ATOF entry was changed; refusing to remove it")
    # Revalidate the same approved workspace grant before changing either store.
    try:
        credential=load_credential(registry,client_id)
        grant=registry.authenticate("Bearer "+credential["token"])
    except (OSError,ValueError):
        grant=None
    if grant and (grant.client_id!=client_id or grant.ide!=ide or grant.root!=root):
        raise ValueError("ATOF authorization belongs to another workspace")
    updated=dict(data)
    updated_servers=dict(servers)
    del updated_servers[NAME]
    updated[key]=updated_servers
    replace_config(target,original,(json.dumps(updated,indent=2,ensure_ascii=False)+"\n").encode("utf-8"))
    registry.revoke(client_id)
    credential_path=location(registry,client_id)
    if credential_path.exists():
        _plain(credential_path,directory=False)
        credential_path.unlink()
    return {"removed":True,"state":"disconnected"}

def export_eclipse(workspace,files,port,*,registry=None,status=service_status):
    """Prepare an approved local grant and token-free JSON for public Eclipse settings.
    Never edit private Copilot preferences or claim server discovery.
    """
    registry=registry or Registry()
    status(port)
    client_id="eclipse-"+secrets.token_hex(8)
    token=registry.approve(client_id,"eclipse",workspace,files)
    try:
        if not any(c.get("id")==client_id and c.get("ide")=="eclipse" for c in status(port)["clients"]):
            raise ValueError("Backend and onboarding must use the same local registry")
        save_credential(registry,client_id,port,token)
    except BaseException:
        registry.revoke(client_id)
        try:location(registry,client_id).unlink(missing_ok=True)
        except (OSError,ValueError):pass
        raise
    return {"client_id":client_id,"ide":"eclipse","configured":False,"registered":True,
            "configuration":{"servers":{NAME:entry("eclipse",sys.executable,client_id)}},
            "model_consumption_verified":False}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ide",choices=["vscode","intellij","eclipse"],required=True)
    p.add_argument("--workspace",required=True);p.add_argument("--allow",action="append",default=[])
    p.add_argument("--discover",action="store_true");p.add_argument("--inspect",action="store_true")
    p.add_argument("--config");p.add_argument("--export-eclipse",action="store_true");p.add_argument("--port",type=int,default=8080)
    p.add_argument("--confirm",action="store_true")
    p.add_argument("--remove",action="store_true")
    a=p.parse_args(argv)
    if a.discover or a.inspect:
        if a.ide=="eclipse" or a.export_eclipse or a.allow or (a.discover and a.inspect):
            p.error("Invalid read-only discovery options")
        try:
            result=discover(a.ide,a.workspace) if a.discover else inspect_registration(a.ide,a.workspace,a.port,a.config) if a.config else {"state":"missing"}
            print(json.dumps(result));return 0
        except Exception:
            print(json.dumps({"state":"unavailable"}));return 1
    if a.remove:
        if a.ide not in ("vscode","intellij") or not a.config or a.allow or a.export_eclipse or a.confirm or a.discover or a.inspect:
            p.error("Invalid removal options")
        try:
            result=disconnect(a.ide,a.workspace,a.config)
            print(json.dumps(result));return 0
        except Exception:
            print("ATOF disconnect failed. The existing configuration was not changed; inspect it manually.",file=sys.stderr)
            return 1
    if not a.confirm or not a.allow:p.error("Explicit file approval required")
    if a.ide=="eclipse":
        if not a.export_eclipse or a.config:p.error("Eclipse requires --export-eclipse and no --config")
    elif not a.config or a.export_eclipse:p.error("Select the personal Copilot config")
    try:
        result=export_eclipse(a.workspace,a.allow,a.port) if a.ide=="eclipse" else connect(a.ide,a.workspace,a.allow,a.port,a.config)
        print(json.dumps(result))
        return 0
    except Exception:
        # Never print config, credential, file content or exception details.
        print("ATOF onboarding failed. Check the universal service port, approved files, personal JSON format and existing ATOF entries.",file=sys.stderr)
        return 1

if __name__=="__main__":raise SystemExit(main())
