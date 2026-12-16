"""Opt-in metadata-only token analytics; not proof of provider savings."""
import os, json, sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from .reporting import applied_response

def db_path():
    if os.getenv("ATOF_ANALYTICS_ENABLED","0") != "1":
        return None
    if os.getenv("ATOF_ANALYTICS_DB"):
        return Path(os.environ["ATOF_ANALYTICS_DB"]).expanduser()
    from .app_paths import analytics_path
    return analytics_path()

def connect(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(str(path),timeout=5)
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("""CREATE TABLE IF NOT EXISTS request_metrics (
      request_id TEXT PRIMARY KEY, timestamp_utc TEXT NOT NULL, agent TEXT NOT NULL,
      intent TEXT NOT NULL, transport TEXT NOT NULL, delivery_status TEXT NOT NULL,
      fidelity_status TEXT NOT NULL, before_estimate INTEGER NOT NULL,
      after_estimate INTEGER, reduction_estimate INTEGER, reduction_pct REAL,
      duration_ms REAL, provider_tokens_saved INTEGER, feature_outcomes_json TEXT NOT NULL)""")
    conn.execute("CREATE TABLE IF NOT EXISTS request_provenance (request_id TEXT PRIMARY KEY, source_kind TEXT NOT NULL, client_surface TEXT NOT NULL DEFAULT 'unknown')")
    if 'client_surface' not in {row[1] for row in conn.execute('PRAGMA table_info(request_provenance)')}:
        conn.execute("ALTER TABLE request_provenance ADD COLUMN client_surface TEXT NOT NULL DEFAULT 'unknown'")
    conn.execute('CREATE TABLE IF NOT EXISTS request_diagnostics (request_id TEXT PRIMARY KEY, control_policy TEXT NOT NULL, decisions_json TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS client_receipts (request_id TEXT PRIMARY KEY, outcome TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS native_events (request_id TEXT PRIMARY KEY, session_ref TEXT NOT NULL, workspace_ref TEXT NOT NULL, event_name TEXT NOT NULL, reason TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS recorded_usage (usage_ref TEXT PRIMARY KEY, timestamp_utc TEXT NOT NULL, source TEXT NOT NULL, summary_json TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS native_turn_refs (request_id TEXT PRIMARY KEY, turn_ref TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS application_effects (request_id TEXT PRIMARY KEY, summary_json TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS delivery_handoffs (request_id TEXT PRIMARY KEY, channel TEXT NOT NULL, client_id TEXT NOT NULL, challenge_digest TEXT NOT NULL, expires_at REAL NOT NULL, emitted_at TEXT)')
    return conn

def record(response, native=None, client_surface=None):
    path=db_path()
    if path is None: return False
    r=(response.report if response.report.execution_transport == 'vscode_chat_tool' else applied_response(response).report)
    features=[{"id":d.feature_id,"status":d.status,"reason":d.reason} for d in r.decisions]
    with closing(connect(path)) as conn, conn:
        conn.execute("INSERT OR IGNORE INTO request_metrics VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (r.request_id,datetime.now(timezone.utc).isoformat(),r.agent,r.intent,
           r.execution_transport,r.delivery_status,r.fidelity_status,
           r.original_estimated_tokens,r.optimized_estimated_tokens,
           r.estimated_reduction_tokens,r.estimated_reduction_percent,
           r.execution_duration_ms,None,json.dumps(features,separators=(",",":"))))
        surface=client_surface if client_surface in ('vscode','intellij','codex_cli','codex_ide','claude_code_cli','claude_code_ide','eclipse') else 'unknown'
        conn.execute("INSERT INTO request_provenance(request_id,source_kind,client_surface) VALUES (?,?,?) ON CONFLICT(request_id) DO UPDATE SET client_surface=CASE WHEN excluded.client_surface!='unknown' THEN excluded.client_surface ELSE request_provenance.client_surface END", (r.request_id, r.source_kind, surface))
        raw = response.report
        # Only registry IDs, fixed decision codes and counts; never store source or prompts.
        trace = [{"id":d.feature_id,"status":d.status,"reason":d.reason,
                  "estimated_before":d.estimated_before,"estimated_after":d.estimated_after}
                 for d in raw.decisions if d.feature_id in _known_features()]
        conn.execute('INSERT OR IGNORE INTO request_diagnostics VALUES (?,?,?)',
                     (r.request_id, raw.control_policy, json.dumps(trace,separators=(',',':'))))
        if native:
            conn.execute('INSERT OR IGNORE INTO native_events VALUES (?,?,?,?,?)',
                         (r.request_id, native['session_ref'], native['workspace_ref'], native['event_name'], native['reason']))
            if native.get('turn_ref'):
                conn.execute('INSERT OR IGNORE INTO native_turn_refs VALUES (?,?)',(r.request_id,native['turn_ref']))
    return True

def _known_features():
    from .registry import FeatureRegistry
    return {f.id for f in FeatureRegistry().all()}

def client_receipt(request_id, outcome):
    """Local client-reported response, not a provider attestation or usage receipt."""
    if outcome not in ('model_response_returned','submission_unconfirmed'):
        raise ValueError('Invalid outcome')
    path = db_path()
    if path is None or not path.is_file():
        return False
    with closing(connect(path)) as conn, conn:
        row = conn.execute(
            "SELECT 1 FROM request_metrics m JOIN request_provenance p USING(request_id) "
            "WHERE m.request_id=? AND m.agent='copilot' AND m.transport='owned_adapter' "
            "AND m.delivery_status='owned_payload_prepared' AND p.source_kind='owned_adapter'",
            (request_id,)).fetchone()
        if row is None:
            return False
        conn.execute('INSERT OR IGNORE INTO client_receipts VALUES (?,?)',(request_id,outcome))
        return conn.execute('SELECT outcome FROM client_receipts WHERE request_id=?',(request_id,)).fetchone()[0] == outcome

def history(limit=50):
    path=db_path()
    if path is None:
        return {"enabled":False,"records":[],"message":"Set ATOF_ANALYTICS_ENABLED=1 to enable local analytics"}
    if not path.is_file():return {"enabled":True,"records":[]}
    with closing(connect(path)) as conn, conn:
        conn.row_factory=sqlite3.Row
        rows=conn.execute("SELECT m.*, COALESCE(p.source_kind, 'legacy_unknown') AS source_kind, COALESCE(NULLIF(p.client_surface,'unknown'),CASE WHEN n.event_name IS NOT NULL THEN 'vscode' ELSE 'unknown' END) AS client_surface, d.control_policy, d.decisions_json, c.outcome AS client_reported_outcome, n.session_ref AS native_session_ref, n.workspace_ref AS native_workspace_ref, n.event_name AS native_event, n.reason AS native_reason, t.turn_ref AS native_turn_ref, a.summary_json AS application_effects_json, h.channel AS handoff_channel, h.emitted_at AS handoff_emitted_at FROM request_metrics m LEFT JOIN request_provenance p ON m.request_id=p.request_id LEFT JOIN request_diagnostics d ON m.request_id=d.request_id LEFT JOIN client_receipts c ON m.request_id=c.request_id LEFT JOIN native_events n ON m.request_id=n.request_id LEFT JOIN native_turn_refs t ON m.request_id=t.request_id LEFT JOIN application_effects a ON m.request_id=a.request_id LEFT JOIN delivery_handoffs h ON m.request_id=h.request_id ORDER BY m.timestamp_utc DESC,m.request_id DESC LIMIT ?",(min(200,max(1,limit)),)).fetchall()
    records=[]
    for row in rows:
        item=dict(row)
        effects=item.pop('application_effects_json',None)
        item['application_effects']=json.loads(effects) if effects else None
        outcomes=json.loads(item.pop('feature_outcomes_json'))
        stored = item.pop('decisions_json')
        item['feature_diagnostics'] = json.loads(stored) if stored is not None else None
        trace = item['feature_diagnostics'] if stored is not None else outcomes
        item['skip_reasons'] = [f for f in trace if f.get('status') != 'executed']
        candidate = item['after_estimate'] is not None and (item['reduction_estimate'] or 0) > 0
        if candidate:
            item['optimization_outcome'] = 'candidate_generated'
        elif item['control_policy'] in ('disabled','request_disabled','settings_unavailable'):
            item['optimization_outcome'] = item['control_policy']
        elif stored is None:
            item['optimization_outcome'] = 'legacy_diagnostics_unavailable'
        elif not trace:
            item['optimization_outcome'] = 'no_eligible_evidence_or_strategy'
        else:
            item['optimization_outcome'] = 'no_accepted_reduction' if any(f['status'] != 'failed' for f in trace) else 'optimizer_failed'
        item['features'] = [f for f in outcomes if f.get('status') == 'executed'] if (item['after_estimate'] is not None and (item['reduction_estimate'] or 0) > 0) else []
        from .delivery_receipts import stage
        item["delivery_stage"]=stage(item)
        item["model_consumption_verified"]=False
        item["provider_savings_verified"]=False
        records.append(item)
    return {"enabled":True,"records":records}

def summary(limit=200):
    data=history(limit); rows=data["records"]
    eligible=[r for r in rows if r["after_estimate"] is not None and (r["reduction_estimate"] or 0)>0]
    before=sum(r["before_estimate"] for r in eligible)
    after=sum(r["after_estimate"] for r in eligible)
    outcomes={}
    by_agent={}
    by_ide={}
    skipped=failed=unknown=0
    for r in rows:
        by_agent[r["agent"]]=by_agent.get(r["agent"],0)+1
        # Native hook events identify VS Code; other records do not reliably
        # identify their IDE, including unacknowledged MCP candidates.
        ide="vscode" if r["native_event"] else "unknown"
        by_ide[ide]=by_ide.get(ide,0)+1
        if r["optimization_outcome"] != "candidate_generated":
            if r["optimization_outcome"] == "legacy_diagnostics_unavailable":
                unknown+=1
            elif any(d.get("status") == "failed" for d in (r["feature_diagnostics"] or [])):
                failed+=1
            else:
                skipped+=1
        for f in r["features"]:
            key=f["id"]+"::"+f["status"];outcomes[key]=outcomes.get(key,0)+1
    return {"enabled":data["enabled"],"total_requests":len(rows),
      "candidate_requests":len(eligible),
      "skipped_requests":skipped,"failed_requests":failed,"unknown_requests":unknown,
      "requests_by_agent":by_agent,"requests_by_ide":by_ide,
      "scope":"latest_at_most_200_records",
      "estimated_original_tokens":before if eligible else None,
      "estimated_optimized_tokens":after if eligible else None,
      "estimated_tokens_removed":max(0,before-after) if eligible else None,
      "estimated_reduction_percent":round(100*(before-after)/before,2) if before else None,
      "feature_outcomes":outcomes,"verified_provider_tokens_saved":None,
      "verified_provider_savings_available":False,"measurement_method":"local_heuristic_estimate",
      "note":"Only reducing candidates included. Not provider billed token savings."}

def filtered_history(*, limit=50, offset=0, start=None, end=None, agent=None, source_kind=None, ide=None):
    """Bounded, parameterized history page for the local dashboard."""
    path=db_path()
    if path is None:
        return {"enabled":False,"records":[],"total":0,"offset":0,"limit":limit}
    if not path.is_file():
        return {"enabled":True,"records":[],"total":0,"offset":0,"limit":limit}
    limit=min(200,max(1,int(limit))); offset=max(0,int(offset))
    where=[]; params=[]
    if start:
        where.append("m.timestamp_utc >= ?"); params.append(start)
    if end:
        where.append("m.timestamp_utc < ?"); params.append(end)
    if agent:
        where.append("m.agent = ?"); params.append(agent)
    if source_kind:
        where.append("COALESCE(p.source_kind, 'legacy_unknown') = ?"); params.append(source_kind)
    if ide:
        where.append("COALESCE(NULLIF(p.client_surface,'unknown'), CASE WHEN n.event_name IS NOT NULL THEN 'vscode' ELSE 'unknown' END) = ?"); params.append(ide)
    clause=(' WHERE '+' AND '.join(where)) if where else ''
    joins=" FROM request_metrics m LEFT JOIN request_provenance p ON m.request_id=p.request_id LEFT JOIN request_diagnostics d ON m.request_id=d.request_id LEFT JOIN client_receipts c ON m.request_id=c.request_id LEFT JOIN native_events n ON m.request_id=n.request_id LEFT JOIN native_turn_refs t ON m.request_id=t.request_id LEFT JOIN application_effects a ON m.request_id=a.request_id LEFT JOIN delivery_handoffs h ON m.request_id=h.request_id"
    with closing(connect(path)) as conn, conn:
        conn.row_factory=sqlite3.Row
        total=conn.execute("SELECT COUNT(*)"+joins+clause,params).fetchone()[0]
        rows=conn.execute("SELECT m.*, COALESCE(p.source_kind, 'legacy_unknown') AS source_kind, COALESCE(NULLIF(p.client_surface,'unknown'),CASE WHEN n.event_name IS NOT NULL THEN 'vscode' ELSE 'unknown' END) AS client_surface, d.control_policy, d.decisions_json, c.outcome AS client_reported_outcome, n.session_ref AS native_session_ref, n.workspace_ref AS native_workspace_ref, n.event_name AS native_event, n.reason AS native_reason, t.turn_ref AS native_turn_ref, a.summary_json AS application_effects_json, h.channel AS handoff_channel, h.emitted_at AS handoff_emitted_at"+joins+clause+" ORDER BY m.timestamp_utc DESC,m.request_id DESC LIMIT ? OFFSET ?",params+[limit,offset]).fetchall()
    # Reuse established evidence interpretation while preserving SQL filtering/page bounds.
    records=[]
    for row in rows:
        item=dict(row); effects=item.pop('application_effects_json',None)
        item['application_effects']=json.loads(effects) if effects else None
        outcomes=json.loads(item.pop('feature_outcomes_json')); stored=item.pop('decisions_json')
        item['feature_diagnostics']=json.loads(stored) if stored is not None else None
        trace=item['feature_diagnostics'] if stored is not None else outcomes
        item['skip_reasons']=[f for f in trace if f.get('status')!='executed']
        candidate=item['after_estimate'] is not None and (item['reduction_estimate'] or 0)>0
        if candidate: item['optimization_outcome']='candidate_generated'
        elif item['control_policy'] in ('disabled','request_disabled','settings_unavailable'): item['optimization_outcome']=item['control_policy']
        elif stored is None: item['optimization_outcome']='legacy_diagnostics_unavailable'
        elif not trace: item['optimization_outcome']='no_eligible_evidence_or_strategy'
        else: item['optimization_outcome']='no_accepted_reduction' if any(f['status']!='failed' for f in trace) else 'optimizer_failed'
        item['features']=[f for f in outcomes if f.get('status')=='executed'] if candidate else []
        from .delivery_receipts import stage
        item['delivery_stage']=stage(item); item['model_consumption_verified']=False; item['provider_savings_verified']=False
        records.append(item)
    return {"enabled":True,"records":records,"total":total,"offset":offset,"limit":limit,
            "has_more":offset+len(records)<total,"coverage":"filtered_sql_page"}

def native_receipt(request_id):
    """Client prepared accepted tool output; no assertion of model consumption."""
    path=db_path()
    if path is None or not path.is_file(): return False
    with closing(connect(path)) as conn, conn:
        row=conn.execute("SELECT 1 FROM request_metrics m JOIN request_provenance p USING(request_id) WHERE m.request_id=? AND m.agent='copilot' AND m.transport='vscode_chat_tool' AND p.source_kind='agent_tool' AND m.reduction_estimate>0 AND m.fidelity_status='passed'",(request_id,)).fetchone()
        if not row: return False
        conn.execute("INSERT OR IGNORE INTO client_receipts VALUES (?,?)",(request_id,"native_tool_output_prepared"))
        return True

def record_usage(usage_ref, source, summary):
    """Explicit counts-only import or received upstream usage; no prompts or credentials."""
    path=db_path()
    if path is None:return False
    if source not in ("copilot_host_journal","codex_gateway_upstream"):raise ValueError("Unknown usage source")
    with closing(connect(path)) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO recorded_usage VALUES (?,?,?,?)",
            (usage_ref,datetime.now(timezone.utc).isoformat(),source,json.dumps(summary,separators=(",",":"))))
    return True

def recorded_usage(limit=50):
    path=db_path()
    if path is None or not path.is_file():return []
    with closing(connect(path)) as conn, conn:
        rows=conn.execute("SELECT usage_ref,timestamp_utc,source,summary_json FROM recorded_usage ORDER BY timestamp_utc DESC LIMIT ?",(min(200,max(1,limit)),)).fetchall()
    return [{"usage_ref":a,"timestamp_utc":b,"source":c,**json.loads(d)} for a,b,c,d in rows]

def record_application_effects(request_id,effects):
    """Counts-only runtime metadata. Never persist the answer, prefix, scope or evidence."""
    keys=("model","status","runtime_features","model_calls","input_tokens","output_tokens",
          "cached_input_tokens","quality_passed","latency_ms","prepared_wire_before","prepared_wire_after","source",
          "cache_hit","output_cap","prompt_cache_requested")
    summary={k:effects[k] for k in keys if k in effects}
    path=db_path()
    if path is None:return False
    with closing(connect(path)) as conn,conn:
        conn.execute("INSERT OR IGNORE INTO application_effects VALUES (?,?)",
                     (request_id,json.dumps(summary,separators=(",",":"))))
    return True
