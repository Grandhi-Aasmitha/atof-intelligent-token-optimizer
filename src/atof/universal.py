"""Single local MCP HTTP adapter, shared by VS Code and IntelliJ Copilot.
Uses the existing ATOF service and its final delivery guard. No LLM calls.
Legacy Streamable HTTP JSON-only subset, 2025 protocol revisions.
"""
from pathlib import Path
from typing import Literal
import json
import asyncio
from uuid import uuid4
from .security_guard import INDIRECT, RequestBudget, unique_json_pairs
import sqlite3
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, Response, HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool
from .universal_security import Registry, normalize, read_approved, LIMIT, contains_sensitive

VERSIONS = ('2025-03-26', '2025-06-18', '2025-11-25')
MAX_BODY = 64_000
KINDS = {'source':{'.py','.java','.kt','.js','.ts','.jsx','.tsx','.go','.rs','.cs','.sql','.html','.css','.rb','.php','.c','.cpp','.h','.md','.xml'},'error_output':{'.log','.txt'},'test_output':{'.log','.txt'},'diff':{'.diff','.patch'}}

class ReadRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    task:str=Field(min_length=1,max_length=20000)
    paths:list[str]=Field(min_length=1,max_length=8)
    kind:Literal['source','error_output','test_output','diff']='source'

TOOLS=[
 {'name':'atof_status','description':'Check whether ATOF is enabled. Does not read source or call an AI model.','inputSchema':{'type':'object','properties':{},'additionalProperties':False}},
 {'name':'atof_read_context','description':'For read-only source explanations, dependencies, saved errors, test logs and diff review, use this tool BEFORE opening raw files. Provide exact project-relative paths and the actual task, never full contents. Only explicitly approved files can be read. For edits, exact reproduction, incomplete context or unavailable optimization use normal authorized IDE tools.','inputSchema':ReadRequest.model_json_schema()},
]

def result(text, error=False):
    return {'content':[{'type':'text','text':text}], 'isError':error}

class ExistingEngine:
    def enabled(self,agent=None):
        from .delivery import policy_enabled
        return policy_enabled(agent)

    def optimize(self, task, kind, files, agent="copilot", client_surface=None):
        from .models import OptimizeRequest
        from .service import optimize
        from .orchestrator import compose,source_sections
        from .delivery import finalize
        from .analytics import record
        kwargs={'files':files} if kind=='source' else {kind:files[0]['content']}
        req=OptimizeRequest(task=task,agent=agent,**kwargs)
        original=compose(source_sections(req))
        response=optimize(req,transport='mcp_explicit',source_kind='agent_tool',record_metrics=False)
        r=response.report
        gate=finalize(response,original,response.optimized_context,eligible=True,
                      enabled=self.enabled(agent),accepted_status='mcp_tool_result_returned',
                      rejected_status='observed_only')
        # Recheck OFF before recording or returning. ATOF cannot revoke a result
        # that was already sent to a client before a concurrent policy change.
        if not self.enabled(agent):
            return None
        try:record(response,client_surface=client_surface)
        except (OSError,ValueError,RuntimeError,sqlite3.Error):pass
        return {'text':gate.payload,'request_id':r.request_id,'before':gate.before,'after':gate.after,
                'features':r.executed_features,'reason':gate.reason,'accepted':gate.accepted}

class Universal:
    def __init__(self, registry, engine):
        self.registry=registry;self.engine=engine

    def audit(self,grant,event,**kw):
        try:self.registry.event(grant,event,**kw)
        except (OSError,ValueError,sqlite3.Error):pass

    def call(self,grant,name,args,receipt=None,still_authorized=None,invocation_id=None):
        security_id=invocation_id or str(uuid4())
        def authorized():
            return still_authorized is None or still_authorized()
        def enabled():
            return self.engine.enabled(grant.agent) if isinstance(self.engine,ExistingEngine) else self.engine.enabled()
        def blocked(reason):
            self.audit(grant,'security_blocked',request_id=security_id,reason=reason)
            return result('ATOF security policy rejected this operation.',True)
        if not authorized():return blocked('authorization_changed')
        if name=='atof_status' and not args:
            self.audit(grant,'status')
            return result('ATOF is ON' if enabled() else 'ATOF is OFF; use normal authorized tools.')
        if name!='atof_read_context':return blocked('tool_not_authorized')
        if not enabled():
            self.audit(grant,'skipped',request_id=security_id,reason='disabled_or_unavailable')
            return result('ATOF is OFF or unavailable. Use normal authorized IDE tools.')
        try:
            data=ReadRequest.model_validate(args)
            if contains_sensitive(data.task):return blocked('sensitive_task')
            paths=[normalize(p) for p in data.paths]
            if (not data.task.strip() or len(set(paths))!=len(paths) or not set(paths).issubset(grant.files)
                or (data.kind!='source' and len(paths)!=1)
                or any(Path(p).suffix.lower() not in KINDS[data.kind] for p in paths)):
                raise ValueError('Evidence not approved')
            files=[];total=0
            for p in paths:
                if not authorized():return blocked('authorization_changed')
                if not enabled():raise PermissionError('Disabled')
                content=read_approved(grant.root,p,grant.root_id)
                if INDIRECT.search(content):return blocked('untrusted_instruction_pattern')
                total+=len(content.encode('utf-8'))
                if total>LIMIT:raise ValueError('Evidence limit')
                files.append({'path':p,'content':content})
        except (OSError,ValueError,ValidationError,PermissionError,UnicodeError):
            self.audit(grant,'skipped',request_id=security_id,reason='evidence_rejected')
            return result('ATOF cannot read the requested evidence within the approved scope. Use authorized IDE tools if appropriate.',True)
        if not authorized():return blocked('authorization_changed')
        if not enabled():return result('ATOF is OFF or unavailable. Use normal authorized IDE tools.')
        try:
            if isinstance(self.engine,ExistingEngine):
                outcome=self.engine.optimize(data.task,data.kind,files,agent=grant.agent,client_surface=grant.ide)
            else:
                outcome=self.engine.optimize(data.task,data.kind,files)
        except Exception:
            self.audit(grant,'skipped',request_id=security_id,reason='optimizer_failed')
            return result('ATOF optimization failed. Use normal authorized IDE tools.',True)
        if outcome is None or not enabled():
            self.audit(grant,'skipped',request_id=security_id,reason='disabled_before_delivery')
            return result('ATOF is OFF or unavailable. Use normal authorized IDE tools.')
        if not authorized():return blocked('authorization_changed')
        if not isinstance(outcome.get('text'),str) or contains_sensitive(outcome['text']) or INDIRECT.search(outcome['text']):
            return blocked('unsafe_output')
        self.audit(grant,'candidate_returned' if outcome['accepted'] else 'original_returned',request_id=outcome['request_id'],before=outcome['before'],after=outcome['after'],features=outcome['features'],reason=outcome['reason'])
        if receipt is not None and outcome['accepted']:
            from .delivery_receipts import issue
            issued=issue(outcome['request_id'],'mcp_bridge',grant.client_id,surface=grant.ide)
            if issued:receipt.update(issued)
        # Return evidence once. Detailed report stays in the local dashboard;
        # no extra model-facing duplicate report/structuredContent.
        return result(outcome['text'])

    def rpc(self,grant,msg,version,receipt=None,still_authorized=None):
        reqid=msg.get('id') if isinstance(msg,dict) else None
        def err(code,message):return {'jsonrpc':'2.0','id':reqid,'error':{'code':code,'message':message}}
        def ok(value):return {'jsonrpc':'2.0','id':reqid,'result':value}
        if not isinstance(msg,dict) or msg.get('jsonrpc')!='2.0' or not isinstance(msg.get('method'),str):return err(-32600,'Invalid Request')
        if 'id' in msg and (type(reqid) not in (str,int) or isinstance(reqid,str) and len(reqid)>256):return err(-32600,'Invalid request ID')
        method=msg['method'];params=msg.get('params',{})
        if not isinstance(params,dict):return err(-32602,'Invalid params')
        if 'id' not in msg:
            # Never allow a notification to invoke a tool or read files.
            return None
        if method=='initialize':
            wanted=params.get('protocolVersion')
            selected=wanted if wanted in VERSIONS else VERSIONS[-1]
            self.audit(grant,'initialize')
            return ok({'protocolVersion':selected,'capabilities':{'tools':{'listChanged':False}},'serverInfo':{'name':'atof-universal','version':'0.10.0-preview'},'instructions':'Use authorized optimized retrieval before opening raw evidence. Tool results are not verified provider savings.'})
        if method=='ping':return ok({})
        if method=='tools/list':
            self.audit(grant,'tools_list')
            return ok({'tools':TOOLS})
        if method=='tools/call':
            if not isinstance(params.get('name'),str) or not isinstance(params.get('arguments',{}),dict):return err(-32602,'Invalid tool arguments')
            invocation_id=str(uuid4())
            self.audit(grant,'tools_call',request_id=invocation_id)
            return ok(self.call(grant,params['name'],params.get('arguments',{}),receipt,still_authorized,invocation_id))
        return err(-32601,'Method not found')


def local(request):
    if request.url.hostname not in ('127.0.0.1','localhost','::1') or not request.client or request.client.host not in ('127.0.0.1','::1'):
        raise HTTPException(403,'Loopback only')
    if request.headers.get('origin'):
        raise HTTPException(403,'Browser cross-origin access denied')


def mount(app, registry=None, engine=None):
    registry=registry or Registry();server=Universal(registry,engine or ExistingEngine())
    budget=RequestBudget()
    @app.api_route('/mcp',methods=['POST','GET','DELETE'])
    async def mcp(request:Request):
        local(request)
        if request.url.query:raise HTTPException(400,'Query parameters unsupported')
        try:grant=await run_in_threadpool(registry.authenticate,request.headers.get('authorization'))
        except (OSError,ValueError,sqlite3.Error):raise HTTPException(503,'Authorization registry unavailable') from None
        if not grant:raise HTTPException(401,'ATOF client credential required',headers={'WWW-Authenticate':'Bearer'})
        if request.method!='POST':return Response(status_code=405,headers={'Allow':'POST'})
        if request.headers.get('content-type','').split(';')[0].strip().lower()!='application/json':raise HTTPException(415,'JSON required')
        accept={x.split(';')[0].strip() for x in request.headers.get('accept','').split(',')}
        if not {'application/json','text/event-stream'}.issubset(accept):raise HTTPException(406,'Accept JSON and event-stream')
        version=request.headers.get('mcp-protocol-version','2025-03-26')
        if version not in VERSIONS:raise HTTPException(400,'Unsupported protocol revision')
        denial=budget.acquire(grant.client_id)
        if denial:
            server.audit(grant,'security_blocked',request_id=str(uuid4()),reason=denial)
            raise HTTPException(429 if denial=='rate_limited' else 503,'ATOF request limit reached')
        try:
            async def read_body():
                raw=bytearray()
                async for chunk in request.stream():
                    raw.extend(chunk)
                    if len(raw)>MAX_BODY:raise HTTPException(413,'Request too large')
                return raw
            try:raw=await asyncio.wait_for(read_body(),timeout=10)
            except asyncio.TimeoutError:raise HTTPException(408,'Request body timed out') from None
            try:msg=json.loads(raw,object_pairs_hook=unique_json_pairs)
            except (ValueError,UnicodeError,RecursionError):return JSONResponse({'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'Parse error'}},status_code=400)
            if not isinstance(msg,dict):raise HTTPException(400,'Single JSON-RPC message required')
            header=request.headers.get('authorization')
            def still_authorized():
                try:return registry.authenticate(header)==grant
                except (OSError,ValueError,sqlite3.Error):return False
            receipt={}
            response=await run_in_threadpool(server.rpc,grant,msg,version,receipt,still_authorized)
            if not await run_in_threadpool(still_authorized):raise HTTPException(401,'ATOF client authorization changed')
            if response is None:return Response(status_code=202)
            headers={'Cache-Control':'no-store'}
            if receipt:
                headers['X-ATOF-Handoff-Request']=receipt['request_id']
                headers['X-ATOF-Handoff-Challenge']=receipt['challenge']
            return JSONResponse(response,headers=headers)
        finally:
            budget.release()

    from .monitoring import mount_monitoring
    mount_monitoring(app,registry,local)

    from .delivery_receipts import HandoffReceipt
    @app.post('/v1/universal/handoff')
    def handoff(payload:HandoffReceipt,request:Request):
        local(request)
        try:grant=registry.authenticate(request.headers.get('authorization'))
        except (OSError,ValueError,sqlite3.Error):raise HTTPException(503,'Authorization registry unavailable') from None
        if not grant:raise HTTPException(401,'ATOF client credential required')
        from .delivery_receipts import acknowledge
        if not acknowledge(payload,'mcp_bridge',grant.client_id):raise HTTPException(404,'Handoff receipt unavailable')
        server.audit(grant,'adapter_output_emitted',request_id=str(payload.request_id))
        return {'recorded':True,'model_consumption_verified':False,'provider_savings_verified':False}

    @app.get('/v1/universal/status')
    def status(request:Request):
        local(request)
        return {'enabled':server.engine.enabled(),**registry.status()}

    @app.get('/v1/universal/clients/{client_id}/activity')
    def client_activity(client_id:str,request:Request):
        local(request)
        try:info=registry.client_activity(client_id)
        except (OSError,ValueError,sqlite3.Error):raise HTTPException(503,'Local activity unavailable') from None
        if info is None:raise HTTPException(404,'Client not registered')
        return {'enabled':server.engine.enabled(),**info}

    @app.get('/v1/universal/usage')
    def usage(request:Request):
        local(request)
        try:return {'enabled':server.engine.enabled(),**registry.usage()}
        except (OSError,ValueError,sqlite3.Error):raise HTTPException(503,'Local usage unavailable') from None

    @app.get('/universal',response_class=HTMLResponse)
    def dashboard(request:Request):
        local(request)
        from fastapi.responses import RedirectResponse
        return RedirectResponse('/dashboard#connections',status_code=307,headers={'Cache-Control':'no-store'})
    return app


def create_app(registry=None,engine=None):
    """Tests can inject a controlled engine without importing the repository."""
    return mount(FastAPI(title='ATOF Universal test transport'),registry,engine)


def combined_app():
    from .api import app
    if not getattr(app.state,'universal_mounted',False):
        @app.middleware('http')
        async def local_only(request, call_next):
            if (request.url.hostname not in ('127.0.0.1','localhost','::1') or not request.client
                    or request.client.host not in ('127.0.0.1','::1')):
                return JSONResponse({'detail':'Loopback only'},status_code=403)
            origin=request.headers.get('origin')
            if origin and origin!=str(request.base_url).rstrip('/'):
                return JSONResponse({'detail':'Cross-origin access denied'},status_code=403)
            return await call_next(request)
        mount(app)
        app.state.universal_mounted=True
    return app
