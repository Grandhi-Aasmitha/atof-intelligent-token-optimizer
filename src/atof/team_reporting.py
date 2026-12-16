"""Opt-in, metadata-only team reports and safe report aggregation."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sqlite3
import zipfile
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid4, uuid5

SCHEMA = "atof-team-report/1"
INSTALLATION_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
PROVENANCE = frozenset(("agent_tool",))
SURFACES = frozenset(("vscode", "intellij", "codex_cli", "codex_ide", "claude_code_cli", "claude_code_ide", "eclipse", "unknown"))
AGENTS = frozenset(("copilot", "codex", "claude"))
OUTCOMES = frozenset(("candidate_generated", "no_accepted_reduction", "optimizer_failed", "disabled", "request_disabled", "settings_unavailable", "no_eligible_evidence_or_strategy", "legacy_diagnostics_unavailable"))
STAGES = frozenset(("adapter_output_emitted", "server_candidate_prepared", "hook_replacement_prepared", "mcp_result_prepared", "observed_only", "candidate_generated", "no_reducing_candidate"))
STATUSES = frozenset(("PASS_LOCAL", "PASS_CONTROLLED_RECEIVER", "NOT_VERIFIED_LIVE", "NOT_VERIFIED_PROVIDER", "NOT_TESTED", "BLOCKED"))
MAX_REPORT_BYTES = 2 * 1024 * 1024


def _utc_now():
    return datetime.now(timezone.utc)


def _iso(value):
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _period(period="weekly", *, end=None):
    if period not in ("daily", "weekly"):
        raise ValueError("Reporting period must be daily or weekly")
    now = _utc_now()
    if end is None:
        end = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if period == "weekly":
            end -= timedelta(days=end.weekday())
    elif isinstance(end, str):
        end = datetime.fromisoformat(end.replace("Z", "+00:00"))
    if not isinstance(end, datetime) or end.tzinfo is None:
        raise ValueError("Period end must be a timezone-aware UTC timestamp")
    end = end.astimezone(timezone.utc)
    if end > now or end.time() != time.min:
        raise ValueError("Only fully closed UTC periods can be reported")
    if period == "weekly" and end.weekday() != 0:
        raise ValueError("Weekly reports must end at Monday 00:00 UTC")
    start = end - (timedelta(days=1) if period == "daily" else timedelta(days=7))
    return start, end


def _db_path():
    from .control import control_path
    return control_path()


def _connect():
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path), timeout=5)
    db.execute("PRAGMA busy_timeout=5000")
    db.execute("""CREATE TABLE IF NOT EXISTS team_reporting_state (
      singleton INTEGER PRIMARY KEY CHECK(singleton=1),
      enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
      mode TEXT NOT NULL DEFAULT 'manual', sharepoint_url TEXT,
      period TEXT NOT NULL DEFAULT 'weekly', frequency TEXT NOT NULL DEFAULT 'manual',
      installation_id TEXT NOT NULL, last_report_id TEXT, last_generated_at TEXT,
      submission_state TEXT NOT NULL DEFAULT 'NOT_GENERATED', last_submission_at TEXT,
      last_submission_report_id TEXT)""")
    return db


def _approved_urls():
    raw = os.environ.get("ATOF_APPROVED_SHAREPOINT_URLS", "")
    return {item.strip().rstrip("/") for item in raw.split(";") if item.strip()}


def _validate_sharepoint_url(value):
    if value in (None, ""):
        return None
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError("SharePoint URL is invalid")
    parts = urlsplit(value)
    normalized = value.rstrip("/")
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password
            or parts.query or parts.fragment or not parts.hostname.lower().endswith(".sharepoint.com")
            or normalized not in _approved_urls()):
        raise ValueError("SharePoint destination must exactly match an approved HTTPS URL")
    return normalized


def settings():
    with closing(_connect()) as db, db:
        row = db.execute("SELECT enabled,mode,sharepoint_url,period,frequency,installation_id,last_report_id,last_generated_at,submission_state,last_submission_at,last_submission_report_id FROM team_reporting_state WHERE singleton=1").fetchone()
        if row is None:
            installation_id = str(uuid4())
            db.execute("INSERT INTO team_reporting_state(singleton,installation_id) VALUES (1,?)", (installation_id,))
            row = (0, "manual", None, "weekly", "manual", installation_id, None, None, "NOT_GENERATED", None, None)
    return {"enabled": bool(row[0]), "mode": row[1], "sharepoint_url": row[2],
            "period": row[3], "frequency": row[4], "installation_id": row[5],
            "last_report_id": row[6], "last_generated_at": row[7],
            "submission_state": row[8], "last_submission_at": row[9],
            "last_submission_report_id": row[10], "automatic_upload_status": "BLOCKED",
            "automatic_upload_reason": "Microsoft Graph authorization is not configured; manual export remains available."}


def save_settings(payload):
    if not isinstance(payload, dict) or set(payload) - {"enabled", "mode", "sharepoint_url", "period", "frequency"}:
        raise ValueError("Unsupported team reporting setting")
    if "enabled" in payload and type(payload["enabled"]) is not bool:
        raise ValueError("enabled must be a boolean")
    mode = payload.get("mode", "manual")
    period = payload.get("period", "weekly")
    frequency = payload.get("frequency", "manual")
    if mode not in ("manual", "automatic") or period not in ("daily", "weekly") or frequency not in ("manual", "daily", "weekly"):
        raise ValueError("Unsupported reporting mode, period, or frequency")
    url = _validate_sharepoint_url(payload.get("sharepoint_url")) if "sharepoint_url" in payload else settings()["sharepoint_url"]
    if mode == "automatic":
        raise ValueError("Automatic upload is blocked until Microsoft Graph authorization is implemented and approved")
    current = settings()
    with closing(_connect()) as db, db:
        db.execute("UPDATE team_reporting_state SET enabled=?,mode=?,sharepoint_url=?,period=?,frequency=? WHERE singleton=1",
                   (int(payload.get("enabled", current["enabled"])), mode, url, period, frequency))
    return settings()


def verify_setup():
    state = settings()
    try:
        approved = _validate_sharepoint_url(state["sharepoint_url"])
        destination = "PASS" if approved else "BLOCKED"
    except ValueError:
        destination = "BLOCKED"
    return {"enabled": state["enabled"], "mode": state["mode"], "period": state["period"],
            "installation_id_valid": bool(INSTALLATION_RE.fullmatch(state["installation_id"])),
            "manual_export": "PASS", "approved_sharepoint_destination": destination,
            "automatic_upload": "BLOCKED", "automatic_upload_reason": state["automatic_upload_reason"],
            "submission_state": state["submission_state"]}


def _feature_ids():
    from .registry import FeatureRegistry
    return {x.id for x in FeatureRegistry().all()}


def _classify(row):
    after, reduction, policy, stored, trace = row
    if after is not None and (reduction or 0) > 0:
        return "candidate_generated"
    if policy in ("disabled", "request_disabled", "settings_unavailable"):
        return policy
    if stored is None:
        return "legacy_diagnostics_unavailable"
    if not trace:
        return "no_eligible_evidence_or_strategy"
    return "no_accepted_reduction" if any(x.get("status") != "failed" for x in trace) else "optimizer_failed"


def generate_report(*, period="weekly", end=None, require_enabled=True):
    state = settings()
    if require_enabled and not state["enabled"]:
        raise PermissionError("Team reporting is disabled until a user opts in")
    start_dt, end_dt = _period(period, end=end)
    start, finish = _iso(start_dt), _iso(end_dt)
    from .analytics import db_path, connect as analytics_connect
    path = db_path()
    records = []
    usage_by_source = {}
    if path is not None and path.is_file():
        with closing(analytics_connect(path)) as db:
            db.row_factory = sqlite3.Row
            records = db.execute("""SELECT m.request_id,m.timestamp_utc,m.agent,m.transport,m.delivery_status,
                m.fidelity_status,m.after_estimate,m.reduction_estimate,m.reduction_pct,m.before_estimate,
                m.feature_outcomes_json,d.control_policy,d.decisions_json,COALESCE(p.client_surface,'unknown') AS client_surface,
                COALESCE(p.source_kind,'legacy_unknown') AS source_kind
                FROM request_metrics m JOIN request_provenance p ON p.request_id=m.request_id
                LEFT JOIN request_diagnostics d ON d.request_id=m.request_id
                WHERE m.timestamp_utc>=? AND m.timestamp_utc<? AND p.source_kind IN (?)
                  AND m.agent IN ('copilot','codex','claude')
                ORDER BY m.timestamp_utc,m.request_id""", (start, finish, "agent_tool")).fetchall()
            usage_by_source = {source: count for source, count in db.execute(
                "SELECT source,COUNT(*) FROM recorded_usage WHERE timestamp_utc>=? AND timestamp_utc<? GROUP BY source",
                (start, finish)).fetchall()}
    by_agent, by_surface, by_outcome, by_fidelity, by_stage = {}, {}, {}, {}, {}
    features, days = {}, {}
    known_features = _feature_ids()
    original = optimized = candidates = 0
    for r in records:
        outcomes = json.loads(r[10] or "[]")
        trace = json.loads(r[12]) if r[12] is not None else outcomes
        row = (r[6], r[7], r[11], r[12], trace)
        outcome = _classify(row)
        stage_source = {"request_id":r[0], "transport":r[3], "delivery_status":r[4],
                        "fidelity_status":r[5], "client_reported_outcome":None}
        from .delivery_receipts import stage
        delivery_stage = stage(stage_source)
        agent, surface = r[2], r[13]
        for group, key in ((by_agent, agent), (by_surface, surface)):
            group.setdefault(key, {"requests":0,"reducing_candidates":0,"original_estimated_tokens":0,
                                   "optimized_estimated_tokens":0,"estimated_tokens_removed":0})["requests"] += 1
        by_outcome[outcome] = by_outcome.get(outcome, 0) + 1
        by_fidelity[r[5]] = by_fidelity.get(r[5], 0) + 1
        by_stage[delivery_stage] = by_stage.get(delivery_stage, 0) + 1
        day = r[1][:10]
        days.setdefault(day, {"requests":0,"reducing_candidates":0,"original_estimated_tokens":0,"optimized_estimated_tokens":0,"estimated_tokens_removed":0})
        days[day]["requests"] += 1
        if outcome == "candidate_generated" and r[6] is not None and r[9] is not None:
            removed = max(0, int(r[9]) - int(r[6]))
            original += int(r[9]); optimized += int(r[6]); candidates += 1
            for group, key in ((by_agent, agent), (by_surface, surface)):
                stats=group[key];stats["reducing_candidates"]+=1
                stats["original_estimated_tokens"]+=int(r[9]);stats["optimized_estimated_tokens"]+=int(r[6]);stats["estimated_tokens_removed"]+=removed
            days[day]["reducing_candidates"] += 1
            days[day]["original_estimated_tokens"] += int(r[9]);days[day]["optimized_estimated_tokens"] += int(r[6]);days[day]["estimated_tokens_removed"] += removed
        for feature in outcomes:
            identifier=feature.get("id")
            if identifier not in known_features:
                continue
            stats=features.setdefault(identifier,{"eligible_requests":0,"executed":0,"skipped":0,"blocked":0,"failed":0})
            stats["eligible_requests"]+=1
            status=feature.get("status")
            if status=="executed":stats["executed"]+=1
            elif status=="blocked":stats["blocked"]+=1
            elif status=="failed":stats["failed"]+=1
            elif status is not None:stats["skipped"]+=1
    request_count=len(records)
    report_key=f"{state['installation_id']}|{start}|{finish}|live_agent_only"
    report_id=str(uuid5(NAMESPACE_URL, "atof-team-report:"+report_key))
    total_removed=max(0,original-optimized) if candidates else None
    report={"schema":SCHEMA,"report_id":report_id,"report_key":str(uuid5(NAMESPACE_URL,"atof-team-report-key:"+report_key)),
      "revision":1,"installation_id":state["installation_id"],"atof_version":__import__('atof').__version__,
      "reporting_period":{"start_utc":start,"end_utc":finish,"period":period,"closed":True},
      "generated_at_utc":_iso(_utc_now()),"measurement_scope":"live_agent_only","report_coverage":
        {"status":"complete_for_retained_records","complete":True,"retained_records_in_period":request_count,
         "matching_records":request_count,"truncated":False,"pagination":"full_period_sql_aggregation"},
      "agent_statistics":by_agent,"ide_statistics":by_surface,"request_statistics":
        {"total_recorded_requests":request_count,"reducing_candidate_count":candidates,
         "original_estimated_context_tokens":original if candidates else None,
         "optimized_estimated_context_tokens":optimized if candidates else None,
         "estimated_tokens_removed":total_removed,
         "estimated_reduction_percent":round(100*total_removed/original,2) if original else None},
      "feature_execution_statistics":features,"optimization_outcomes":by_outcome,
      "fidelity_status_counts":by_fidelity,"delivery_stage_counts":by_stage,"daily_trends":days,
      "verification_levels":{"level_1":"PASS_LOCAL" if candidates else "NOT_TESTED",
         "level_2":"PASS_CONTROLLED_RECEIVER" if any(k in by_stage for k in ("adapter_output_emitted","model_response_returned")) else "NOT_TESTED",
         "level_3":"NOT_VERIFIED_LIVE","level_4":"NOT_VERIFIED_PROVIDER",
         "model_consumption_verified":False,"provider_savings_verified":False},
      "actual_provider_usage":{"status":"UNVERIFIED","observations_available":bool(usage_by_source),
         "observations_by_source":usage_by_source,"tokens_saved":None,"billing_savings_verified":False},
      "actual_cost_savings":"Unverified"}
    validate_report(report)
    with closing(_connect()) as db, db:
        db.execute("UPDATE team_reporting_state SET last_report_id=?,last_generated_at=?,submission_state='PENDING_MANUAL_UPLOAD' WHERE singleton=1",
                   (report_id,report["generated_at_utc"]))
    return report


def validate_report(report):
    expected={"schema","report_id","report_key","revision","installation_id","atof_version","reporting_period","generated_at_utc","measurement_scope","report_coverage","agent_statistics","ide_statistics","request_statistics","feature_execution_statistics","optimization_outcomes","fidelity_status_counts","delivery_stage_counts","daily_trends","verification_levels","actual_provider_usage","actual_cost_savings"}
    if not isinstance(report,dict) or set(report)!=expected or report.get("schema")!=SCHEMA:
        raise ValueError("Unsupported schema or report fields")
    if type(report["revision"]) is not int or report["revision"]!=1:raise ValueError("Unsupported report revision")
    if not isinstance(report["report_id"],str) or not re.fullmatch(r"[0-9a-f-]{36}",report["report_id"]):raise ValueError("Invalid report ID")
    if not isinstance(report["installation_id"],str) or not INSTALLATION_RE.fullmatch(report["installation_id"]):raise ValueError("Invalid installation ID")
    if report["measurement_scope"]!="live_agent_only":raise ValueError("Unsupported measurement scope")
    period=report["reporting_period"]
    if not isinstance(period,dict) or set(period)!={"start_utc","end_utc","period","closed"} or period["closed"] is not True:
        raise ValueError("Reporting period must be closed and bounded")
    try:
        start=datetime.fromisoformat(period["start_utc"].replace("Z","+00:00"));end=datetime.fromisoformat(period["end_utc"].replace("Z","+00:00"))
    except (ValueError,AttributeError):raise ValueError("Invalid reporting period timestamps") from None
    if start.tzinfo is None or end.tzinfo is None or end<=start or period["period"] not in ("daily","weekly"):
        raise ValueError("Invalid reporting period")
    start=start.astimezone(timezone.utc);end=end.astimezone(timezone.utc)
    expected_duration=timedelta(days=1 if period["period"]=="daily" else 7)
    if start.time()!=time.min or end.time()!=time.min or end-start!=expected_duration or (period["period"]=="weekly" and end.weekday()!=0):
        raise ValueError("Report period boundaries or duration are invalid")
    raw_key=f"{report['installation_id']}|{period['start_utc']}|{period['end_utc']}|live_agent_only"
    if report["report_key"]!=str(uuid5(NAMESPACE_URL,"atof-team-report-key:"+raw_key)):raise ValueError("Invalid report key")
    if report["report_id"]!=str(uuid5(NAMESPACE_URL,"atof-team-report:"+raw_key)):raise ValueError("Report ID does not match its report key")
    if not isinstance(report["atof_version"],str) or len(report["atof_version"])>64:raise ValueError("Invalid ATOF version")
    try: generated=datetime.fromisoformat(report["generated_at_utc"].replace("Z","+00:00"))
    except (ValueError,AttributeError):raise ValueError("Invalid report generation timestamp") from None
    if generated.tzinfo is None:raise ValueError("Report generation timestamp must include a timezone")
    stats=report["request_statistics"]
    req_fields={"total_recorded_requests","reducing_candidate_count","original_estimated_context_tokens","optimized_estimated_context_tokens","estimated_tokens_removed","estimated_reduction_percent"}
    if not isinstance(stats,dict) or set(stats)!=req_fields:raise ValueError("Invalid request statistics")
    for key in ("total_recorded_requests","reducing_candidate_count"):
        if type(stats[key]) is not int or stats[key]<0:raise ValueError("Request counts must be nonnegative integers")
    if stats["reducing_candidate_count"]>stats["total_recorded_requests"]:raise ValueError("Candidate count exceeds request count")
    values=[stats[k] for k in ("original_estimated_context_tokens","optimized_estimated_context_tokens","estimated_tokens_removed")]
    if any(type(x) is not int or x<0 for x in values) and not all(x is None for x in values):raise ValueError("Token estimates must be unavailable or nonnegative integers")
    if all(x is not None for x in values):
        original,optimized,removed=values
        if optimized>original or original-optimized!=removed:raise ValueError("Token reduction arithmetic is inconsistent")
        pct=report["request_statistics"]["estimated_reduction_percent"]
        if not isinstance(pct,(float,int)) or abs(pct-(100*removed/original if original else 0))>0.011:raise ValueError("Aggregate reduction percentage is inconsistent")
    elif stats["estimated_reduction_percent"] is not None:raise ValueError("Unavailable estimates cannot have a percentage")
    known=_feature_ids()
    for identifier,counts in report["feature_execution_statistics"].items():
        if identifier not in known or not isinstance(counts,dict) or set(counts)!={"eligible_requests","executed","skipped","blocked","failed"}:
            raise ValueError("Unknown feature or invalid feature statistics")
        if any(type(v) is not int or v<0 for v in counts.values()):raise ValueError("Feature counts must be nonnegative integers")
    for group,allowed in ((report["agent_statistics"],AGENTS),(report["ide_statistics"],SURFACES)):
        if not isinstance(group,dict) or not set(group)<=allowed:raise ValueError("Unapproved agent or IDE surface")
        for values in group.values():
            if not isinstance(values,dict) or set(values)!={"requests","reducing_candidates","original_estimated_tokens","optimized_estimated_tokens","estimated_tokens_removed"} or any(type(v) is not int or v<0 for v in values.values()):raise ValueError("Invalid agent or IDE aggregates")
        if sum(v["requests"] for v in group.values())!=stats["total_recorded_requests"] or sum(v["reducing_candidates"] for v in group.values())!=stats["reducing_candidate_count"]:raise ValueError("Agent or IDE aggregates do not match request totals")
        if group and stats["estimated_tokens_removed"] is not None:
            for token_key,overall_key in (("original_estimated_tokens","original_estimated_context_tokens"),("optimized_estimated_tokens","optimized_estimated_context_tokens"),("estimated_tokens_removed","estimated_tokens_removed")):
                if sum(v[token_key] for v in group.values())!=stats[overall_key]:raise ValueError("Agent or IDE token estimates do not match request totals")
    if set(report["optimization_outcomes"])-OUTCOMES or any(type(v) is not int or v<0 for v in report["optimization_outcomes"].values()):raise ValueError("Unapproved optimization outcome")
    if set(report["delivery_stage_counts"])-STAGES or any(type(v) is not int or v<0 for v in report["delivery_stage_counts"].values()):raise ValueError("Unapproved delivery stage")
    for distribution in (report["optimization_outcomes"],report["delivery_stage_counts"],report["fidelity_status_counts"]):
        if sum(distribution.values())!=stats["total_recorded_requests"]:raise ValueError("Request classifications do not match total requests")
    for day,counts in report["daily_trends"].items():
        if (not re.fullmatch(r"\d{4}-\d{2}-\d{2}",day) or not isinstance(counts,dict)
                or set(counts)!={"requests","reducing_candidates","original_estimated_tokens","optimized_estimated_tokens","estimated_tokens_removed"}
                or any(type(v) is not int or v<0 for v in counts.values())
                or counts["reducing_candidates"]>counts["requests"]):raise ValueError("Invalid daily trend row")
        if not period["start_utc"][:10]<=day<period["end_utc"][:10]:raise ValueError("Daily trend falls outside its reporting period")
    if sum(x["requests"] for x in report["daily_trends"].values())!=stats["total_recorded_requests"]:raise ValueError("Daily trend request counts do not match total")
    usage=report["actual_provider_usage"]
    if (not isinstance(usage,dict) or set(usage)!={"status","observations_available","observations_by_source","tokens_saved","billing_savings_verified"}
            or usage["status"]!="UNVERIFIED" or type(usage["observations_available"]) is not bool
            or usage["observations_available"]!=bool(usage["observations_by_source"])
            or set(usage["observations_by_source"])-{"copilot_host_journal","codex_gateway_upstream"}
            or any(type(v) is not int or v<0 for v in usage["observations_by_source"].values())
            or usage["tokens_saved"] is not None or usage["billing_savings_verified"] is not False):raise ValueError("Invalid or overstated provider usage observations")
    if not isinstance(report["fidelity_status_counts"],dict) or any(not isinstance(k,str) or len(k)>64 or type(v) is not int or v<0 for k,v in report["fidelity_status_counts"].items()):raise ValueError("Invalid fidelity counts")
    levels=report["verification_levels"]
    if not isinstance(levels,dict) or set(levels)!={"level_1","level_2","level_3","level_4","model_consumption_verified","provider_savings_verified"} or any(levels[k] not in STATUSES for k in ("level_1","level_2","level_3","level_4")) or levels["model_consumption_verified"] is not False or levels["provider_savings_verified"] is not False:raise ValueError("Invalid verification evidence")
    coverage=report["report_coverage"]
    if (not isinstance(coverage,dict) or set(coverage)!={"status","complete","retained_records_in_period","matching_records","truncated","pagination"}
            or coverage["status"]!="complete_for_retained_records" or coverage["complete"] is not True
            or coverage["truncated"] is not False or coverage["pagination"]!="full_period_sql_aggregation"
            or any(type(coverage[k]) is not int or coverage[k]<0 for k in ("retained_records_in_period","matching_records"))
            or coverage["retained_records_in_period"]!=stats["total_recorded_requests"]
            or coverage["matching_records"]!=stats["total_recorded_requests"]):raise ValueError("Incomplete or invalid report coverage")
    return report


def aggregate_reports(reports):
    """Validate, deduplicate and aggregate non-overlapping report periods."""
    duplicates, conflicts, rejected = [], [], []
    by_key={}; blocked_keys=set()
    for index,report in enumerate(reports):
        try:
            validate_report(report)
            # Generation time is transport metadata; repeated exports of an
            # unchanged report for the same period remain idempotent.
            comparable={k:v for k,v in report.items() if k!="generated_at_utc"}
            canonical=json.dumps(comparable,sort_keys=True,separators=(",",":"))
            key=report["report_key"]
            if key in blocked_keys:
                conflicts.append(index);continue
            if key in by_key:
                if by_key[key][0]==canonical:duplicates.append(index)
                else:
                    conflicts.extend((by_key[key][2],index))
                    del by_key[key]
                    blocked_keys.add(key)
                continue
            by_key[key]=(canonical,report,index)
        except (ValueError,TypeError,KeyError) as exc:
            rejected.append({"index":index,"reason":str(exc)[:120]})
    entries=list(by_key.values())
    overlaps=[]; overlapping_indices=set()
    for i,(canonical,left,left_index) in enumerate(entries):
        lp=left["reporting_period"]
        left_start=datetime.fromisoformat(lp["start_utc"].replace("Z","+00:00"));left_end=datetime.fromisoformat(lp["end_utc"].replace("Z","+00:00"))
        for right_canonical,right,right_index in entries[i+1:]:
            if left["installation_id"]!=right["installation_id"]:continue
            rp=right["reporting_period"]
            right_start=datetime.fromisoformat(rp["start_utc"].replace("Z","+00:00"));right_end=datetime.fromisoformat(rp["end_utc"].replace("Z","+00:00"))
            if left_start<right_end and right_start<left_end:
                overlapping_indices.update((left_index,right_index))
                overlaps.append((left_index,right_index))
    overlap_members=overlapping_indices
    accepted=[report for _,report,index in entries if index not in overlap_members]
    def merge_counts(target,source,fields=None):
        fields=fields or source.keys()
        for key,values in source.items():
            row=target.setdefault(key,{field:0 for field in fields})
            for field in fields:row[field]+=values.get(field,0)
    agent_statistics={};ide_statistics={};feature_statistics={};daily_trends={}
    outcomes={};fidelity={};delivery={};verification={};provider_sources={}
    totals={"reporting_installations":len({x["installation_id"] for x in accepted}),"reports_accepted":len(accepted),
            "duplicates":len(duplicates),"conflicts":len(set(conflicts)),"overlap_reports":len(overlap_members),"rejected":len(rejected),
            "requests":0,"reducing_candidates":0,"original_estimated_context_tokens":0,
            "optimized_estimated_context_tokens":0,"estimated_tokens_removed":0}
    for report in accepted:
        s=report["request_statistics"];totals["requests"]+=s["total_recorded_requests"]
        totals["reducing_candidates"]+=s["reducing_candidate_count"]
        if s["estimated_tokens_removed"] is not None:
            totals["original_estimated_context_tokens"]+=s["original_estimated_context_tokens"]
            totals["optimized_estimated_context_tokens"]+=s["optimized_estimated_context_tokens"]
            totals["estimated_tokens_removed"]+=s["estimated_tokens_removed"]
        merge_counts(agent_statistics,report["agent_statistics"],("requests","reducing_candidates","original_estimated_tokens","optimized_estimated_tokens","estimated_tokens_removed"))
        merge_counts(ide_statistics,report["ide_statistics"],("requests","reducing_candidates","original_estimated_tokens","optimized_estimated_tokens","estimated_tokens_removed"))
        merge_counts(feature_statistics,report["feature_execution_statistics"],("eligible_requests","executed","skipped","blocked","failed"))
        merge_counts(daily_trends,report["daily_trends"],("requests","reducing_candidates","original_estimated_tokens","optimized_estimated_tokens","estimated_tokens_removed"))
        for source,target in ((report["optimization_outcomes"],outcomes),(report["fidelity_status_counts"],fidelity),(report["delivery_stage_counts"],delivery)):
            for name,count in source.items():target[name]=target.get(name,0)+count
        for name in ("level_1","level_2","level_3","level_4"):
            value=report["verification_levels"][name];verification[value]=verification.get(value,0)+1
        for source,count in report["actual_provider_usage"]["observations_by_source"].items():provider_sources[source]=provider_sources.get(source,0)+count
    original=totals["original_estimated_context_tokens"]
    totals["weighted_estimated_reduction_percent"]=round(100*totals["estimated_tokens_removed"]/original,2) if original else None
    totals["provider_savings_verified"]=False
    request_totals={**totals,"estimated_reduction_percent":totals["weighted_estimated_reduction_percent"]}
    if totals["reducing_candidates"]==0:
        for key in ("original_estimated_context_tokens","optimized_estimated_context_tokens","estimated_tokens_removed"):
            request_totals[key]=None
    team_analytics={"request_statistics":request_totals,
        "agent_statistics":agent_statistics,"ide_statistics":ide_statistics,"feature_execution_statistics":feature_statistics,
        "daily_trends":daily_trends,"optimization_outcomes":outcomes,"fidelity_status_counts":fidelity,
        "delivery_stage_counts":delivery,"verification_status_counts":verification,
        "provider_usage":{"observations_by_source":provider_sources,"tokens_saved":None,"billing_savings_verified":False}}
    return {"accepted_reports":accepted,"duplicate_indices":duplicates,"conflicting_indices":conflicts,
            "overlap_indices":sorted(overlap_members),"overlapping_report_pairs":[list(pair) for pair in overlaps],
            "rejected_reports":rejected,"data_quality":totals,"team_analytics":team_analytics}


def csv_bundle(report):
    validate_report(report)
    datasets={
      "report_coverage.csv":[{"report_id":report["report_id"],"report_key":report["report_key"],"installation_id":report["installation_id"],"period_start_utc":report["reporting_period"]["start_utc"],"period_end_utc":report["reporting_period"]["end_utc"],**report["report_coverage"]}],
      "request_statistics.csv":[{"report_id":report["report_id"],"report_key":report["report_key"],"installation_id":report["installation_id"],"agent":"all_live_agents","surface":"all_surfaces",**report["request_statistics"]}],
      "agent_analytics.csv":[{"report_id":report["report_id"],"report_key":report["report_key"],"installation_id":report["installation_id"],"agent":agent,**stats} for agent,stats in report["agent_statistics"].items()],
      "ide_analytics.csv":[{"report_id":report["report_id"],"report_key":report["report_key"],"installation_id":report["installation_id"],"surface":surface,**stats} for surface,stats in report["ide_statistics"].items()],
      "feature_analytics.csv":[{"report_id":report["report_id"],"report_key":report["report_key"],"installation_id":report["installation_id"],"feature_id":identifier,**stats} for identifier,stats in report["feature_execution_statistics"].items()],
      "daily_trends.csv":[{"report_id":report["report_id"],"report_key":report["report_key"],"installation_id":report["installation_id"],"date_utc":day,**stats} for day,stats in report["daily_trends"].items()],
      "verification_status.csv":[{"report_id":report["report_id"],"report_key":report["report_key"],"installation_id":report["installation_id"],**report["verification_levels"]}],
      "provider_usage.csv":[{"report_id":report["report_id"],"report_key":report["report_key"],"installation_id":report["installation_id"],
        "status":report["actual_provider_usage"]["status"],
        "observations_available":report["actual_provider_usage"]["observations_available"],
        "copilot_host_journal_observations":report["actual_provider_usage"]["observations_by_source"].get("copilot_host_journal",0),
        "codex_gateway_upstream_observations":report["actual_provider_usage"]["observations_by_source"].get("codex_gateway_upstream",0),
        "tokens_saved":report["actual_provider_usage"]["tokens_saved"],
        "billing_savings_verified":report["actual_provider_usage"]["billing_savings_verified"]}],
    }
    fields={
      "report_coverage.csv":("report_id","report_key","installation_id","period_start_utc","period_end_utc","status","complete","retained_records_in_period","matching_records","truncated","pagination"),
      "request_statistics.csv":("report_id","report_key","installation_id","agent","surface","total_recorded_requests","reducing_candidate_count","original_estimated_context_tokens","optimized_estimated_context_tokens","estimated_tokens_removed","estimated_reduction_percent"),
      "agent_analytics.csv":("report_id","report_key","installation_id","agent","requests","reducing_candidates","original_estimated_tokens","optimized_estimated_tokens","estimated_tokens_removed"),
      "ide_analytics.csv":("report_id","report_key","installation_id","surface","requests","reducing_candidates","original_estimated_tokens","optimized_estimated_tokens","estimated_tokens_removed"),
      "feature_analytics.csv":("report_id","report_key","installation_id","feature_id","eligible_requests","executed","skipped","blocked","failed"),
      "daily_trends.csv":("report_id","report_key","installation_id","date_utc","requests","reducing_candidates","original_estimated_tokens","optimized_estimated_tokens","estimated_tokens_removed"),
      "verification_status.csv":("report_id","report_key","installation_id","level_1","level_2","level_3","level_4","model_consumption_verified","provider_savings_verified"),
      "provider_usage.csv":("report_id","report_key","installation_id","status","observations_available","copilot_host_journal_observations","codex_gateway_upstream_observations","tokens_saved","billing_savings_verified"),
    }
    output=io.BytesIO()
    with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as archive:
        for filename,rows in datasets.items():
            keys=fields[filename]
            stream=io.StringIO(newline="");writer=csv.DictWriter(stream,fieldnames=keys,extrasaction="ignore");writer.writeheader()
            for row in rows:
                safe={k:("'"+v if isinstance(v,str) and v[:1] in ("=","+","-","@","\t","\r") else v) for k,v in row.items()}
                writer.writerow(safe)
            archive.writestr(filename,stream.getvalue())
    return output.getvalue()


def record_manual_submission(report_id, *, confirmed):
    if confirmed is not True:
        raise ValueError("Manual submission requires explicit user confirmation")
    state=settings()
    try: approved_destination=_validate_sharepoint_url(state["sharepoint_url"])
    except ValueError: approved_destination=None
    if approved_destination is None:
        raise ValueError("Manual upload confirmation requires an approved SharePoint destination")
    if not state["enabled"] or state["last_report_id"]!=report_id or state["submission_state"]!="PENDING_MANUAL_UPLOAD":
        raise ValueError("Only the pending generated report can be confirmed")
    now=_iso(_utc_now())
    with closing(_connect()) as db, db:
        db.execute("UPDATE team_reporting_state SET submission_state='USER_CONFIRMED',last_submission_at=?,last_submission_report_id=? WHERE singleton=1",(now,report_id))
    return settings()


def main(argv=None):
    import argparse
    parser=argparse.ArgumentParser(description="Validate or aggregate local ATOF team reports")
    sub=parser.add_subparsers(dest="command",required=True)
    validate=sub.add_parser("validate");validate.add_argument("report",type=Path)
    aggregate=sub.add_parser("aggregate");aggregate.add_argument("reports",nargs="+",type=Path)
    args=parser.parse_args(argv)
    if args.command=="validate":
        if args.report.stat().st_size>MAX_REPORT_BYTES:raise SystemExit("Report exceeds size limit")
        print(json.dumps({"status":"ACCEPTED","report_id":validate_report(json.loads(args.report.read_text(encoding="utf-8")))["report_id"]}))
    else:
        reports=[]
        for path in args.reports:
            try:
                if path.stat().st_size>MAX_REPORT_BYTES:raise ValueError("Report exceeds size limit")
                reports.append(json.loads(path.read_text(encoding="utf-8")))
            except (OSError,ValueError,json.JSONDecodeError) as exc:reports.append({"bad_input":str(exc)[:80]})
        result=aggregate_reports(reports)
        print(json.dumps({"data_quality":result["data_quality"],"team_analytics":result["team_analytics"],
          "duplicate_indices":result["duplicate_indices"],"conflicting_indices":result["conflicting_indices"],
          "overlap_indices":result["overlap_indices"],"overlapping_report_pairs":result["overlapping_report_pairs"],
          "rejected_reports":result["rejected_reports"]},indent=2))
        if result["data_quality"]["rejected"] or result["data_quality"]["conflicts"] or result["data_quality"]["overlap_reports"]:return 1
    return 0


if __name__=="__main__":raise SystemExit(main())
