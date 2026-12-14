from fastapi import FastAPI, HTTPException, Request
from urllib.parse import urlsplit
from ..control import ControlSettings, snapshot, save_settings
from ..models import OptimizeRequest, OptimizeResponse
from ..registry import FeatureRegistry
from ..package_data import read_text
from ..service import optimize
from ..reporting import applied_response

app=FastAPI(title='ATOF Phase 8',version='0.8.0')
DASHBOARD_REVISION = 'universal-team-v21'
NO_CACHE_HEADERS = {'Cache-Control':'no-store, no-cache, must-revalidate, max-age=0',
                    'Pragma':'no-cache', 'Expires':'0',
                    'X-ATOF-Dashboard-Revision':DASHBOARD_REVISION}

@app.get('/health')
def health():
    return {'status':'ok','phase':8,'dashboard_revision':DASHBOARD_REVISION}

@app.get('/v1/features')
def features():
    catalog=FeatureRegistry().all()
    return {'count':len(catalog),'implemented_count':sum(f.implemented for f in catalog),'features':[vars(f) for f in catalog]}

@app.post('/v1/analyze',response_model=OptimizeResponse)
def analyze_request(payload:OptimizeRequest):
    payload=payload.model_copy(update={'execute':False})
    return optimize(payload)

@app.post('/v1/optimize',response_model=OptimizeResponse)
def optimize_request(payload:OptimizeRequest):
    return applied_response(optimize(payload))

@app.get('/v1/engines')
def engines():
    from ..engines.registry import EngineRegistry
    supported = EngineRegistry().capabilities()
    return {'count':len(supported),'engines':[vars(item) for item in supported],
            'external_token_optimizer':'not_installed_license_review_required'}

@app.get('/v1/reporting/capabilities')
def reporting_capabilities():
    return {'estimate':'local_heuristic_estimate',
            'provider_usage':'unavailable_no_provider_receipt',
            'verified_token_savings':'requires_matched_provider_on_off_trials',
            'fidelity':'conservative_required_anchor_checks_not_semantic_equivalence',
            'retention':'in_memory_request_only_no_audit_database'}

@app.get('/v1/agents/capabilities')
def agent_capabilities():
    from ..agent_capabilities import capabilities, AGENTS
    return {agent: capabilities(agent) for agent in AGENTS}

# Local unauthenticated developer dashboard: bind server to loopback only.
from fastapi.responses import HTMLResponse
from ..analytics import history as analytics_history, summary as analytics_summary, filtered_history
from fastapi.responses import Response
import csv, io, json, uuid

@app.get('/dashboard',response_class=HTMLResponse,include_in_schema=False)
def dashboard():
    return HTMLResponse(read_text("ui/dashboard.html"),
                        headers=NO_CACHE_HEADERS)

@app.get('/v1/analytics/history')
def dashboard_history(limit:int=50):
    return analytics_history(limit)

@app.get('/v1/analytics/summary')
def dashboard_summary(limit:int=200):
    return analytics_summary(limit)

@app.get('/v1/analytics/report')
def analytics_report(request: Request, start: str | None=None, end: str | None=None,
                     agent: str | None=None, source_kind: str | None=None,
                     limit: int=200, offset: int=0, ide: str | None=None):
    _local_control_access(request)
    allowed_surfaces={'vscode','intellij','codex_cli','codex_ide','claude_code_cli','claude_code_ide','eclipse','unknown'}
    if ide and ide not in allowed_surfaces: raise HTTPException(400,'Unsupported IDE/CLI surface')
    page=filtered_history(limit=limit,offset=offset,start=start,end=end,agent=agent,source_kind=source_kind,ide=ide)
    rows=page['records']; candidates=[r for r in rows if r['optimization_outcome']=='candidate_generated']
    before=sum(r['before_estimate'] for r in candidates); after=sum(r['after_estimate'] for r in candidates)
    by_agent={}; by_ide={}; by_day={}; outcomes={}; feature_counts={}; feature_stats={}
    for r in rows:
        by_agent[r['agent']]=by_agent.get(r['agent'],0)+1
        surface=r['client_surface'];by_ide[surface]=by_ide.get(surface,0)+1
        day=r['timestamp_utc'][:10]; by_day[day]=by_day.get(day,0)+1
        outcomes[r['optimization_outcome']]=outcomes.get(r['optimization_outcome'],0)+1
        for f in r['features']: feature_counts[f['id']]=feature_counts.get(f['id'],0)+1
        for f in (r.get('feature_diagnostics') or r['features']):
            stats=feature_stats.setdefault(f['id'],{"eligible_requests":0,"executed":0,"skipped":0,"blocked":0,"failed":0,"latest_execution":None})
            stats['eligible_requests']+=1
            status=f.get('status')
            if status=='executed':
                stats['executed']+=1
                if stats['latest_execution'] is None or r['timestamp_utc']>stats['latest_execution']:stats['latest_execution']=r['timestamp_utc']
            elif status in ('blocked','failed'): stats[status]+=1
            elif status is not None: stats['skipped']+=1
    from .. import __version__
    return {"schema":"atof-local-report/1","atof_version":__version__,"report_id":str(uuid.uuid4()),"generated_at":__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),
      "enabled":page['enabled'],"filters":{"start":start,"end":end,"agent":agent,"source_kind":source_kind},
      "scope":{"returned":len(rows),"matching":page['total'],"offset":offset,"limit":page['limit'],"has_more":page['has_more'],"coverage":"bounded_page_latest_first"},
      "requests_by_agent":by_agent,"requests_by_ide":by_ide,"requests_by_day":by_day,"outcomes":outcomes,"feature_execution_counts":feature_counts,"feature_analytics":feature_stats,
      "candidate_requests":len(candidates),"estimated_original_tokens":before if candidates else None,
      "estimated_optimized_tokens":after if candidates else None,"estimated_tokens_removed":max(0,before-after) if candidates else None,
      "estimated_reduction_percent":round(100*(before-after)/before,2) if before else None,
      "verified_provider_tokens_saved":None,"provider_savings_verified":False,
      "actual_cost_savings":"Unverified","verification_status":"NOT_TESTED","records":rows}

@app.get('/v1/analytics/export')
def export_analytics(request: Request, format: str='json', start: str | None=None, end: str | None=None,
                     agent: str | None=None, source_kind: str | None=None, ide: str | None=None):
    _local_control_access(request)
    if format not in ('json','csv'): raise HTTPException(400,'format must be json or csv')
    report=analytics_report(request,start,end,agent,source_kind,200,0,ide)
    # Exports are metadata-only and omit session, workspace, turn and handoff references.
    for row in report['records']:
        for key in ('native_session_ref','native_workspace_ref','native_turn_ref','handoff_channel','handoff_emitted_at'):
            row.pop(key,None)
    if format=='json':
        return Response(json.dumps(report,ensure_ascii=False),media_type='application/json',
                        headers={'Content-Disposition':'attachment; filename="atof-local-report.json"'})
    out=io.StringIO(newline=''); fields=('timestamp_utc','request_id','agent','client_surface','source_kind','transport','optimization_outcome','before_estimate','after_estimate','reduction_estimate','reduction_pct','fidelity_status','delivery_stage')
    writer=csv.DictWriter(out,fieldnames=fields); writer.writeheader()
    for row in report['records']:
        safe={k:row.get(k) for k in fields}
        for key,value in safe.items():
            if isinstance(value,str) and value[:1] in ('=','+','-','@','\t','\r'): safe[key]="'"+value
        writer.writerow(safe)
    return Response(out.getvalue(),media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition':'attachment; filename="atof-local-report.csv"'})

# Phase 21 team reporting is opt-in and manual by default. All writes use the
# same loopback/origin guard as the local control center.
@app.get('/v1/team-report/settings')
def team_report_settings(request: Request):
    _local_control_access(request)
    from ..team_reporting import settings
    return settings()

@app.put('/v1/team-report/settings')
def team_report_save_settings(request: Request, payload: dict):
    _local_control_access(request, write=True)
    from ..team_reporting import save_settings
    try: return save_settings(payload)
    except (ValueError, PermissionError) as exc: raise HTTPException(400, str(exc)) from exc

@app.get('/v1/team-report/verify')
def team_report_verify(request: Request):
    _local_control_access(request)
    from ..team_reporting import verify_setup
    return verify_setup()

@app.post('/v1/team-report/generate')
def team_report_generate(request: Request, period: str | None=None):
    _local_control_access(request, write=True)
    from ..team_reporting import generate_report, settings
    try: return generate_report(period=period or settings()['period'])
    except PermissionError as exc: raise HTTPException(403, str(exc)) from exc
    except ValueError as exc: raise HTTPException(400, str(exc)) from exc

@app.get('/v1/team-report/export')
def team_report_export(request: Request, format: str='json'):
    _local_control_access(request)
    if format not in ('json','csv'): raise HTTPException(400,'format must be json or csv')
    from ..team_reporting import generate_report, settings, csv_bundle
    try: report=generate_report(period=settings()['period'])
    except PermissionError as exc: raise HTTPException(403,str(exc)) from exc
    if format=='json':
        return Response(json.dumps(report,ensure_ascii=False),media_type='application/json',
                        headers={'Content-Disposition':'attachment; filename="atof-team-report.json"'})
    return Response(csv_bundle(report),media_type='application/zip',
                    headers={'Content-Disposition':'attachment; filename="atof-team-report-csv.zip"'})

@app.post('/v1/team-report/submission')
def team_report_submission(request: Request, payload: dict):
    _local_control_access(request, write=True)
    from ..team_reporting import record_manual_submission
    try: return record_manual_submission(payload.get('report_id'),confirmed=payload.get('confirmed'))
    except ValueError as exc: raise HTTPException(400,str(exc)) from exc

# Phase 7: explicit user-selected text, not automatic interception.
from ..ide import IDERequest, optimize_selection

@app.post('/v1/ide/optimize', response_model=OptimizeResponse)
def ide_optimize(request: IDERequest):
    return applied_response(optimize_selection(request))

@app.post('/v1/verification')
def verification():
    """Run synthetic fixtures; records local metadata only if enabled."""
    from ..verify_platform import verify
    return verify()

@app.post('/v1/compare')
def compare_request(payload: OptimizeRequest):
    """Matched local evidence comparison; no model calls."""
    if payload.agent != 'custom_api':
        raise HTTPException(status_code=400, detail='Live agent comparisons require the actual agent integration')
    off = applied_response(optimize(payload.model_copy(update={'optimization_enabled':False, 'execute':True}), source_kind='developer_test'))
    on = applied_response(optimize(payload.model_copy(update={'optimization_enabled':True, 'execute':True}), source_kind='developer_test'))
    return {'off':off, 'on':on, 'measurement':'local_heuristic_estimate', 'provider_savings_verified':False}

@app.get('/v1/integrations/capabilities')
def integration_inventory():
    from ..premodel import integration_capabilities
    return integration_capabilities()

@app.post('/v1/integrations/verify')
def verify_controlled_delivery():
    """Fixed synthetic evidence only; never invokes an external provider."""
    from ..premodel import verify
    return verify()

@app.post('/v1/diagnostics/optimize', response_model=OptimizeResponse)
def diagnostic_optimize(payload: OptimizeRequest):
    return applied_response(optimize(payload, source_kind='developer_test'))

@app.get('/v1/dashboard/state')
def dashboard_state(request_id: str | None = None):
    from ..feature_state import state
    return state(request_id)

@app.post('/v1/detect')
def detect_features(payload: OptimizeRequest):
    """Read-only planning diagnostics. No execution, storage or model calls."""
    from ..detection import detect
    return detect(payload)

@app.post('/v1/verification/detection')
def verify_dynamic_detection():
    from ..detection import verify_detection
    return verify_detection()

def _local_control_access(request: Request, *, write=False):
    # Browser writes must be same-origin and carry a non-simple custom header.
    # No cross-origin access or DNS-rebinding host names. Loopback only.
    try:
        host = urlsplit("//" + request.headers.get("host", "")).hostname
    except ValueError:
        host = None
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise HTTPException(403, "Local control endpoint requires a loopback host")
    origin = request.headers.get("origin")
    if origin and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Cross-origin control access denied")
    if write and request.headers.get("x-atof-control") != "1":
        raise HTTPException(403, "Explicit local control header required")


@app.post('/v1/verification/quick')
def quick_verification(request: Request):
    _local_control_access(request, write=True)
    from ..quick_verify import automated
    import subprocess
    try:
        report=automated()
        from ..registry import FeatureRegistry
        from ..package_data import read_text
        from .. import __version__
        from ..runtime import package_version
        feature_count=len(FeatureRegistry().all())
        dashboard_available=bool(read_text('ui/dashboard.html'))
        registry_path=__import__('atof.app_paths',fromlist=['universal_registry_path']).universal_registry_path()
        agent_count=activity_count=0;agent_status='NOT_TESTED'
        if registry_path.is_file():
            try:
                from ..universal_security import Registry
                evidence=Registry(registry_path).status()
                agent_count=len(evidence['clients']);activity_count=len(evidence['activity'])
                agent_status='PASS' if agent_count and activity_count else 'BLOCKED' if agent_count else 'NOT_TESTED'
            except (OSError,ValueError,__import__('sqlite3').Error): agent_status='BLOCKED'
        report['system_checks']=[
            {'name':'Runtime connectivity','status':'PASS','scope':'The managed local runtime served this authorized verification request.'},
            {'name':'Runtime version compatibility','status':'PASS' if package_version()==__version__ else 'FAIL','version':package_version(),'expected_version':__version__},
            {'name':'Dashboard and API availability','status':'PASS' if dashboard_available else 'FAIL','scope':'Dashboard resource and API route are available.'},
            {'name':'Feature registry integrity','status':'PASS' if feature_count==48 and report.get('total_features')==48 else 'FAIL','registered_features':feature_count},
            {'name':'Registered agent evidence','status':agent_status,'registered_clients':agent_count,'retained_activity_events':activity_count,'model_consumption_verified':False},
            {'name':'Actual live model verification','status':'NOT_TESTED','model_consumption_verified':False,'provider_savings_verified':False},
        ]
        return report
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
        raise HTTPException(
            503, f"Verification unavailable or already running: {type(exc).__name__}: {exc}"
        ) from None

@app.get('/v1/verification/live-status')
def quick_live_status(request: Request):
    _local_control_access(request)
    from ..quick_verify import live_status
    return live_status()

@app.post('/v1/verification/compare-journals')
async def quick_compare_journals(request: Request):
    _local_control_access(request, write=True)
    from ..quick_verify import journal_comparison, MAX_JOURNAL_BYTES
    from starlette.concurrency import run_in_threadpool
    import json, asyncio
    async def read():
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > MAX_JOURNAL_BYTES * 4:
                raise OverflowError()
        return bytes(raw)
    try:
        payload = json.loads(await asyncio.wait_for(read(), timeout=15))
        if (not isinstance(payload, dict) or set(payload) != {"off", "on", "matched", "quality"}
                or payload["matched"] is not True or payload["quality"] is not True):
            raise ValueError()
        return await run_in_threadpool(journal_comparison, payload["off"], payload["on"], matched=True, quality=True)
    except OverflowError:
        raise HTTPException(413, "Journal upload exceeds limit") from None
    except asyncio.TimeoutError:
        raise HTTPException(408, "Journal upload timed out") from None
    except (ValueError, TypeError, RecursionError):
        raise HTTPException(422, "Use two distinct single-session Copilot JSONL journals with matching model and valid usage") from None

@app.get('/v1/control')
def get_control(request: Request):
    _local_control_access(request)
    return snapshot()


@app.put('/v1/control')
def put_control(settings: ControlSettings, request: Request):
    _local_control_access(request, write=True)
    try:
        save_settings(settings)
    except (OSError, ValueError, __import__('sqlite3').Error):
        raise HTTPException(503, "Could not save local control settings") from None
    return snapshot()

@app.get('/v1/adapters')
def adapter_inventory():
    from ..adapter_policy import inventory
    return {"adapters":inventory(), "automatic_interception_verified":False}


@app.post('/v1/adapters/{adapter_id}/prepare')
def prepare_adapter(adapter_id: str, payload: OptimizeRequest, request: Request):
    """Local owned-input preparation only; never forwards requests to providers."""
    from ..adapters import AgentAdapter, UnsupportedAdapter
    _local_control_access(request)
    if request.headers.get("x-atof-adapter") != "1":
        raise HTTPException(403, "Explicit owned adapter header required")
    try:
        return AgentAdapter(adapter_id).prepare(payload).public()
    except UnsupportedAdapter:
        raise HTTPException(409, "Adapter does not support owned input preparation") from None
    except ValueError:
        raise HTTPException(400, "Invalid owned adapter request") from None

from pydantic import BaseModel, ConfigDict, StrictBool

class ControlSwitch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool

@app.put('/v1/control/enabled')
def put_control_enabled(settings: ControlSwitch, request: Request):
    from ..control import set_enabled
    _local_control_access(request, write=True)
    try:
        set_enabled(settings.enabled)
    except (OSError, ValueError, __import__('sqlite3').Error):
        raise HTTPException(503, "Could not save local control settings") from None
    return snapshot()


# Scoped policy is an additional gate, never an override of global OFF.
from ..control import ScopedAgent, set_agent_enabled

@app.put('/v1/control/agents/{agent}')
def put_agent_control(agent:ScopedAgent,settings:ControlSwitch,request:Request):
    _local_control_access(request,write=True)
    try:set_agent_enabled(agent,settings.enabled)
    except (OSError,ValueError,__import__('sqlite3').Error):
        raise HTTPException(503,"Could not save agent policy") from None
    return snapshot()


# Phase 9: browser-owned requests only. No extension-origin exemption.
from ..browser import BrowserRequest
from fastapi.responses import Response

BROWSER_HEADERS = {
    **NO_CACHE_HEADERS,
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
    "X-Content-Type-Options":"nosniff",
    "Referrer-Policy":"no-referrer",
    "X-Frame-Options":"DENY",
}

@app.get('/browser',response_class=HTMLResponse,include_in_schema=False)
def browser_page(request: Request):
    _local_control_access(request)
    return HTMLResponse(read_text("ui/browser.html"),headers=BROWSER_HEADERS)

@app.get('/browser/client.js',include_in_schema=False)
def browser_script(request: Request):
    _local_control_access(request)
    return Response(read_text("ui/browser.js"),
                    media_type='application/javascript',headers=BROWSER_HEADERS)

@app.get('/v1/browser/status')
def browser_status(request: Request):
    _local_control_access(request)
    from ..browser import status
    return status()

def _browser_submission_access(request: Request):
    _local_control_access(request)
    # Require actual same-origin browser request, explicit non-simple header
    # and JSON. No CORS, extension access, arbitrary URL, model or key fields.
    if (request.headers.get("origin") != str(request.base_url).rstrip("/") or
        request.headers.get("x-atof-browser") != "1" or
        request.headers.get("content-type","").split(";")[0].strip().lower() != "application/json" or
        request.headers.get("sec-fetch-site","same-origin") != "same-origin"):
        raise HTTPException(403,"Explicit same-origin browser request required")

@app.post("/v1/browser/preview")
def browser_preview(request: Request):
    _browser_submission_access(request)
    from ..browser import preview
    return preview()

@app.post("/v1/browser/ask")
def browser_ask(payload: BrowserRequest, request: Request):
    _browser_submission_access(request)
    from ..browser import ask
    try:
        return ask(payload)
    except PermissionError:
        raise HTTPException(403,"Browser provider disabled, unconfigured, or consent missing") from None
    except ValueError:
        raise HTTPException(400,"Invalid browser request") from None


from ..structured import StructuredRequest

@app.get('/v1/features/readiness')
def feature_readiness():
    from ..readiness import readiness
    return readiness()

@app.post('/v1/structured/optimize')
def structured_optimize(payload: StructuredRequest, request: Request):
    from ..structured import optimize_structured
    _local_control_access(request)
    if request.headers.get("x-atof-structured") != "1":
        raise HTTPException(403,"Explicit structured caller header required")
    try:
        return optimize_structured(payload)
    except PermissionError:
        raise HTTPException(403,"Structured input authorization required") from None

@app.post('/v1/verification/structured')
def verify_structured_features():
    from ..verify_structured import verify
    return verify()


@app.post('/v1/integrations/vscode-chat/optimize', response_model=OptimizeResponse)
def vscode_chat_optimize(payload: OptimizeRequest, request: Request):
    """Source retrieval tool; no provider call or native interception."""
    _local_control_access(request)
    if request.headers.get("x-atof-adapter") != "1":
        raise HTTPException(403, "Explicit local adapter header required")
    artifacts = [v for v in (payload.diff, payload.test_output, payload.error_output) if v]
    if (not ((1 <= len(payload.files) <= 8 and all(f.content for f in payload.files) and not artifacts)
             or (not payload.files and len(artifacts) == 1)) or
        sum(len(f.content.encode('utf-8')) for f in payload.files) + sum(len(v.encode('utf-8')) for v in artifacts) > 300000 or
        any((payload.context, payload.tool_output)) or
        payload.feature_override is not None or not payload.execute or payload.delivery_mode != "return_payload"):
        raise HTTPException(400, "Expected bounded authorized source files or one saved diagnostic artifact")
    from ..universal_security import contains_sensitive
    if any(contains_sensitive(value) for value in [payload.task, *artifacts, *(f.content for f in payload.files)]):
        raise HTTPException(403, "Sensitive evidence or task rejected")
    return optimize(payload.model_copy(update={"agent":"copilot"}), transport="vscode_chat_tool", source_kind="agent_tool")


from typing import Literal
from uuid import UUID

class ClientReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    outcome: Literal["model_response_returned", "submission_unconfirmed"]

@app.post('/v1/integrations/vscode-owned/receipt')
def vscode_owned_receipt(payload: ClientReceipt, request: Request):
    """Advisory local client receipt; never upgrades native or provider verification."""
    _local_control_access(request)
    if request.headers.get("x-atof-adapter") != "1":
        raise HTTPException(403, "Explicit local adapter header required")
    from ..analytics import client_receipt
    try:
        recorded = client_receipt(str(payload.request_id), payload.outcome)
    except (OSError, ValueError, __import__('sqlite3').Error):
        raise HTTPException(503, "Receipt storage unavailable") from None
    return {"recorded": recorded, "provider_savings_verified": False,
            "model_consumption_verified": False, "scope": "client_reported_only"}

@app.post('/v1/integrations/vscode-native/observe')
def vscode_native_observe(payload: OptimizeRequest, request: Request):
    """Prompt event observation only: no prompt replacement or evidence retrieval."""
    _local_control_access(request)
    if request.headers.get("x-atof-adapter") != "1":
        raise HTTPException(403, "Explicit local adapter header required")
    if any((payload.files,payload.diff,payload.test_output,payload.error_output,payload.context,payload.tool_output)):
        raise HTTPException(400,"Prompt observation accepts task only")
    if not snapshot().get("settings",{}).get("enabled") or not snapshot().get("available"):
        return {"observed":False,"reason":"disabled_or_unavailable"}
    result=optimize(OptimizeRequest(task=payload.task,agent="copilot",execute=False,delivery_mode="observe_only"),transport="vscode_chat_tool",source_kind="agent_tool",record_metrics=False)
    result.report.delivery_status="observed_only"
    from ..analytics import record
    record(result)
    return {"observed":True,"request_id":result.report.request_id,"intent":result.report.intent,"model_consumption_verified":False}

class NativeReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID

@app.post('/v1/integrations/vscode-native/receipt')
def vscode_native_receipt(payload: NativeReceipt, request: Request):
    _local_control_access(request)
    if request.headers.get("x-atof-adapter") != "1":
        raise HTTPException(403,"Explicit local adapter header required")
    from ..analytics import native_receipt
    return {"recorded":native_receipt(str(payload.request_id)),"model_consumption_verified":False,"provider_savings_verified":False}

from ..native_runtime import NativeEvent
from ..delivery_receipts import HandoffReceipt

@app.post('/v1/integrations/copilot-native/handoff')
def copilot_native_handoff(payload:HandoffReceipt,request:Request):
    _local_control_access(request)
    if request.headers.get('x-atof-adapter')!='1':raise HTTPException(403,'Explicit local adapter header required')
    from ..delivery_receipts import acknowledge
    if not acknowledge(payload,'native_hook'):raise HTTPException(404,'Handoff receipt unavailable')
    return {'recorded':True,'model_consumption_verified':False,'provider_savings_verified':False}

@app.post('/v1/integrations/copilot-native/event')
def copilot_native_event(payload: NativeEvent, request: Request):
    _local_control_access(request)
    if request.headers.get("x-atof-adapter") != "1":
        raise HTTPException(403,"Explicit local adapter header required")
    from ..native_runtime import process
    return process(payload)

@app.get('/v1/analytics/recorded-usage')
def recorded_usage_history(request: Request, limit:int=50):
    _local_control_access(request)
    from ..analytics import recorded_usage
    return {"records":recorded_usage(limit),"provider_savings_verified":False}

@app.post('/v1/verification/review-five')
def verify_review_five():
    """Fixed public synthetic fixtures only; never performs a paid call."""
    from ..review_runtime import review
    return review()

from ..application import ApplicationRequest

@app.post('/v1/applications/prepare')
def prepare_application(payload: ApplicationRequest, request: Request):
    """Authorized application REST adapter; caller owns actual provider submission."""
    _local_control_access(request)
    if request.headers.get("x-atof-adapter")!="1":
        raise HTTPException(403,"Explicit application adapter header required")
    from ..application import prepare
    try:return prepare(payload).public()
    except PermissionError:raise HTTPException(403,"Application evidence authorization required") from None
    except ValueError:raise HTTPException(400,"Invalid application request") from None

@app.get('/v1/hybrid/status')
def hybrid_status(request: Request):
    _local_control_access(request)
    from ..hybrid import status
    return status()
