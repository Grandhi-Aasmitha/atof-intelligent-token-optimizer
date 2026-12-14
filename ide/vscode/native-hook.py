"""Command hook entrypoint, stdlib only. Fail open, output JSON only."""
import hashlib
import json
import os
from pathlib import Path
import sys
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.parse import urlsplit

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

_pending_handoff=None

def main(event_name=None):
    global _pending_handoff
    _pending_handoff=None
    name=event_name or sys.argv[1]
    raw=sys.stdin.buffer.read(1500001)
    if len(raw)>1500000:return {}
    event=json.loads(raw)
    if not isinstance(event,dict):return {}
    workspace=Path(os.environ["ATOF_NATIVE_WORKSPACE"]).resolve(strict=True)
    cwd=Path(event["cwd"]).resolve(strict=True)
    if cwd!=workspace and workspace not in cwd.parents:return {}
    sid=event.get("sessionId",event.get("session_id"))
    if not isinstance(sid,str) or not sid or len(sid)>512:return {}
    base=os.environ["ATOF_NATIVE_ORIGIN"]
    url=urlsplit(base)
    if url.scheme!="http" or url.hostname not in ("127.0.0.1","localhost","::1") or url.username or url.password or url.path not in ("","/") or url.query or url.fragment:return {}
    opener=build_opener(ProxyHandler({}),NoRedirect())
    if os.environ.get("ATOF_NATIVE_MANAGED")=="1":
        # Never transmit prompt/tool text to an unrelated listener on the port.
        # Resolve the same registered runtime as the backend. The workspace
        # identity must never be overwritten by the runtime directory.
        from atof.runtime import root as runtime_root, interpreter, read, private
        directory=runtime_root()
        private(directory)
        if Path(sys.executable).absolute()!=interpreter(directory).absolute():return {}
        config=read(directory)
        if not config or config["autostart"] is not True or url.hostname!="127.0.0.1" or url.port!=config["port"]:return {}
        with opener.open(base.rstrip("/")+"/v1/runtime/status",timeout=2) as res:
            identity=json.loads(res.read(4097))
        if identity.get("schema")!=config["schema"] or identity.get("id")!=config.get("id") or identity.get("port")!=config.get("port"):return {}
    with opener.open(base.rstrip("/")+"/v1/control",timeout=2) as res:
        state=json.load(res)
    def allowed(state):
        scoped=state.get("agent_states")
        return (state.get("available") is True and state.get("settings",{}).get("enabled") is True
                and (scoped is None or scoped.get("copilot",{}).get("effective_enabled") is True))
    if not allowed(state):return {}
    workspace_ref=digest(os.path.normcase(str(workspace)))
    out={"event":name,"session_ref":digest(workspace_ref+":"+sid),"workspace_ref":workspace_ref}
    # Only use an explicit host ID when supplied. Do not infer turn identity from time or prompt text.
    turn=event.get("turnId",event.get("turn_id"))
    if isinstance(turn,str) and 0<len(turn)<=512:out["turn_ref"]=digest(out["session_ref"]+":"+turn)
    if name in ("userPromptSubmitted","userPromptTransformed"):
        task=event.get("prompt","")
        if isinstance(task,str) and len(task)<=20000:out["task"]=task
        if name=="userPromptTransformed":
            transformed=event.get("transformedPrompt",event.get("transformed_prompt"))
            if isinstance(transformed,str) and len(transformed)<=300000:out["transformed_prompt"]=transformed
    if name=="postToolUse":
        tool=event.get("toolName",event.get("tool_name",""))
        args=event.get("toolArgs",event.get("tool_input",{}))
        result=event.get("toolResult",event.get("tool_result",{}))
        if isinstance(args,str) and len(args)<64000:
            try:args=json.loads(args)
            except ValueError:args={}
        if isinstance(tool,str) and len(tool)<=128:out["tool"]=tool
        if isinstance(args,dict):
            cmd=args.get("command",args.get("cmd",""))
            if isinstance(cmd,str) and len(cmd)<=20000:out["command"]=cmd
        if isinstance(tool,str) and tool.lower() in {"bash","powershell","run_in_terminal","terminal","shell"} and isinstance(result,dict) and result.get("resultType",result.get("result_type"))=="success" and set(result).issubset({"resultType","result_type","textResultForLlm","text_result_for_llm"}):
            text=result.get("textResultForLlm",result.get("text_result_for_llm",""))
            if isinstance(text,str) and len(text)<=300000:
                out["result"]=text;out["successful"]=True
    req=Request(base.rstrip("/")+"/v1/integrations/copilot-native/event",data=json.dumps(out).encode("utf-8"),headers={"Content-Type":"application/json","X-ATOF-Adapter":"1"},method="POST")
    with opener.open(req,timeout=8) as res:
        response=json.load(res)
    output=response.get("hook_output",{}) if isinstance(response,dict) else {}
    def accepted(value):
        global _pending_handoff
        # Recheck the policy immediately before emitting the replacement.
        with opener.open(base.rstrip("/")+"/v1/control",timeout=2) as res:
            latest=json.load(res)
        if not allowed(latest):return {}
        receipt=response.get("handoff_receipt")
        if isinstance(receipt,dict) and set(receipt)=={"request_id","challenge"}:
            _pending_handoff=(opener,base,receipt)
        return value
    # Only documented mutation shapes for this event; no permission override.
    if name=="userPromptTransformed" and isinstance(output,dict) and set(output)=={"modifiedTransformedPrompt"}:
        value=output["modifiedTransformedPrompt"]
        if isinstance(value,str) and value.strip() and len(value.encode("utf-8"))<len(out.get("transformed_prompt","").encode("utf-8")):return accepted(output)
    if name=="postToolUse" and isinstance(output,dict) and set(output)=={"modifiedResult"}:
        result=output["modifiedResult"]
        if isinstance(result,dict) and set(result)=={"resultType","textResultForLlm"} and result["resultType"]=="success":
            text=result["textResultForLlm"]
            if isinstance(text,str) and text.strip() and len(text.encode("utf-8"))<len(out.get("result","").encode("utf-8")):return accepted(output)
    return {}

def emitted():
    global _pending_handoff
    pending=_pending_handoff;_pending_handoff=None
    if not pending:return
    try:
        opener,base,receipt=pending
        req=Request(base.rstrip("/")+"/v1/integrations/copilot-native/handoff",
            data=json.dumps(receipt).encode(),headers={"Content-Type":"application/json","X-ATOF-Adapter":"1"},method="POST")
        with opener.open(req,timeout=1) as res:res.read(4096)
    except Exception:pass

if __name__=="__main__":
    try:result=main()
    except Exception:result={}
    print(json.dumps(result),flush=True)
    if result:emitted()
