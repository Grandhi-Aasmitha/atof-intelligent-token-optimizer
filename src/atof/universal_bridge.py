"""Credential-aware local stdio-to-HTTP bridge; no optimization or model calls.

A single approved project grant is shared with the universal HTTP service.
Windows credentials are protected by current-user DPAPI. POSIX credentials
are stored in an owner-only file. The local OS account is the trust boundary.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import sys
from urllib.request import build_opener, Request, HTTPRedirectHandler, ProxyHandler
from .universal_security import Registry, ID, TOKEN, _plain

MAX_REQUEST=64000
MAX_REPLY=8000000

def _dpapi(data, *, decrypt=False):
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_=[("cbData",wintypes.DWORD),("pbData",ctypes.POINTER(ctypes.c_ubyte))]
    inp=(ctypes.c_ubyte*len(data)).from_buffer_copy(data)
    src=Blob(len(data),ctypes.cast(inp,ctypes.POINTER(ctypes.c_ubyte)))
    dst=Blob()
    crypt=ctypes.WinDLL("crypt32",use_last_error=True)
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.LocalFree.argtypes=[ctypes.c_void_p]
    kernel.LocalFree.restype=ctypes.c_void_p
    # CRYPTPROTECT_UI_FORBIDDEN; no machine-wide scope, no UI prompt.
    func=crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    func.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.POINTER(Blob),ctypes.c_void_p,
                   ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    func.restype=wintypes.BOOL
    if not func(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dst)):
        raise OSError("Windows credential protection failed")
    try:return ctypes.string_at(dst.pbData,dst.cbData)
    finally:kernel.LocalFree(ctypes.cast(dst.pbData,ctypes.c_void_p))

def protect(data):
    return _dpapi(data) if os.name=="nt" else data

def unprotect(data):
    return _dpapi(data,decrypt=True) if os.name=="nt" else data

def location(registry,client_id):
    if not ID.fullmatch(client_id):raise ValueError("Invalid client ID")
    folder=registry.path.parent/"bridge"
    folder.mkdir(parents=True,mode=0o700,exist_ok=True)
    st=_plain(folder,directory=True)
    if folder.resolve()!=folder.absolute():raise ValueError("Linked credential directory")
    if os.name!="nt" and (st.st_uid!=os.getuid() or st.st_mode&0o077):
        raise PermissionError("Private credential directory required")
    return folder/(client_id+".credential")

def save_credential(registry,client_id,port,token):
    if type(port) is not int or not 1<=port<=65535 or not TOKEN.fullmatch(token):raise ValueError("Invalid credential")
    path=location(registry,client_id)
    data=protect(json.dumps({"port":port,"token":token}).encode())
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"wb") as out:out.write(data)
    except BaseException:
        path.unlink(missing_ok=True)
        raise

def load_credential(registry,client_id):
    path=location(registry,client_id)
    before=_plain(path,directory=False)
    if os.name!="nt" and (before.st_uid!=os.getuid() or before.st_mode&0o077):
        raise PermissionError("Private credential required")
    fd=os.open(path,os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0))
    with os.fdopen(fd,"rb") as stream:
        current=os.fstat(stream.fileno())
        if (before.st_dev,before.st_ino)!=(current.st_dev,current.st_ino) or current.st_size>16384:
            raise ValueError("Credential changed")
        raw=stream.read(16385)
    value=json.loads(unprotect(raw))
    if set(value)!={"port","token"} or type(value["port"]) is not int or not 1<=value["port"]<=65535 or not TOKEN.fullmatch(value["token"]):
        raise ValueError("Invalid credential")
    return value

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def opener():
    return build_opener(ProxyHandler({}),NoRedirect())

def service_status(port):
    if type(port) is not int or not 1<=port<=65535:raise ValueError("Invalid port")
    with opener().open("http://127.0.0.1:"+str(port)+"/v1/universal/status",timeout=5) as response:
        raw=response.read(MAX_REPLY+1)
    if len(raw)>MAX_REPLY:raise ValueError("Response too large")
    value=json.loads(raw)
    if not isinstance(value,dict) or type(value.get("enabled")) is not bool or not isinstance(value.get("clients"),list):
        raise ValueError("Universal backend unavailable")
    return value

class Bridge:
    def __init__(self,registry,client_id):
        self.registry=registry;self.client_id=client_id
        self.version="2025-03-26"
        self.pending_handoff=None

    def forward(self,msg):
        self.pending_handoff=None
        if not isinstance(msg,dict) or msg.get("jsonrpc")!="2.0" or not isinstance(msg.get("method"),str):
            raise ValueError("Invalid MCP message")
        reqid=msg.get("id")
        try:
            # Credential and backend authorization are checked on each call.
            c=load_credential(self.registry,self.client_id)
            from .runtime import root,read,interpreter,ensure
            directory=root()
            if Path(sys.executable).absolute()==interpreter(directory).absolute():
                config=read(directory)
                if not config or config["port"]!=c["port"]:raise ValueError("Managed registration port changed")
                ensure(directory)
            raw=json.dumps(msg,separators=(",",":"),ensure_ascii=False).encode()
            if len(raw)>MAX_REQUEST:raise ValueError("Message too large")
            request=Request("http://127.0.0.1:"+str(c["port"])+"/mcp",data=raw,headers={
                "Content-Type":"application/json","Accept":"application/json, text/event-stream",
                "Authorization":"Bearer "+c["token"],"MCP-Protocol-Version":self.version},method="POST")
            with opener().open(request,timeout=20) as response:
                if response.status==202 and "id" not in msg:return None
                payload=response.read(MAX_REPLY+1)
                receipt_id=response.headers.get('X-ATOF-Handoff-Request')
                challenge=response.headers.get('X-ATOF-Handoff-Challenge')
            if len(payload)>MAX_REPLY:raise ValueError("Response too large")
            value=json.loads(payload)
            if "id" not in msg:return None
            if not isinstance(value,dict) or value.get("jsonrpc")!="2.0" or value.get("id")!=reqid:
                raise ValueError("Unexpected response")
            if msg["method"]=="initialize" and "result" in value:
                version=value["result"].get("protocolVersion")
                if version not in ("2025-03-26","2025-06-18","2025-11-25"):raise ValueError("Unsupported revision")
                self.version=version
            if (msg["method"]=="tools/call" and msg.get("params",{}).get("name")=="atof_read_context"
                and receipt_id and challenge and isinstance(value.get("result"),dict)
                and value["result"].get("isError") is False):
                from .delivery_receipts import HandoffReceipt
                try:
                    receipt=HandoffReceipt(request_id=receipt_id,challenge=challenge)
                    self.pending_handoff=(c,receipt.model_dump(mode="json"))
                except ValueError:pass
            return value
        except Exception:
            if "id" not in msg:return None
            return {"jsonrpc":"2.0","id":reqid,"error":{"code":-32000,"message":"ATOF unavailable or authorization revoked; use normal approved tools."}}

    def emitted(self):
        # Acknowledge only after serve() has written and flushed the response.
        pending=self.pending_handoff;self.pending_handoff=None
        if pending is None:return
        try:
            c,receipt=pending
            request=Request("http://127.0.0.1:"+str(c["port"])+"/v1/universal/handoff",
                data=json.dumps(receipt).encode(),headers={"Content-Type":"application/json",
                "Authorization":"Bearer "+c["token"]},method="POST")
            with opener().open(request,timeout=1) as response:response.read(4096)
        except Exception:pass

def serve(bridge,stdin=None,stdout=None):
    stdin=stdin or sys.stdin.buffer;stdout=stdout or sys.stdout.buffer
    while True:
        line=stdin.readline(MAX_REQUEST+2)
        if not line:return
        if len(line)>MAX_REQUEST+1:return
        try:reply=bridge.forward(json.loads(line))
        except (ValueError,TypeError):reply={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Invalid MCP message"}}
        if reply is not None:
            wire=json.dumps(reply,separators=(",",":"),ensure_ascii=False).encode()+b"\n"
            written=stdout.write(wire)
            if written!=len(wire):raise OSError("Incomplete adapter output")
            stdout.flush()
            bridge.emitted()

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument("--id",required=True)
    a=p.parse_args(argv);serve(Bridge(Registry(),a.id))

if __name__=="__main__":main()
