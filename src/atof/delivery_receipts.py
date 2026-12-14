"""Correlated local adapter handoff receipts, never provider attestations.

Only a recorded reducing candidate is eligible. The backend creates an opaque
short-lived challenge for a specific request, adapter and (for MCP) grant.
The adapter acknowledges it after flushing its validated stdout envelope.
This is local client-reported evidence, not proof the host read or used it.
"""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from .analytics import db_path, connect

CHANNELS={"native_hook","mcp_bridge"}
TTL=300
RETENTION=2000

class HandoffReceipt(BaseModel):
    model_config=ConfigDict(extra="forbid")
    request_id:UUID
    challenge:str=Field(pattern=r"^[A-Za-z0-9_-]{43}$")

def digest(value):
    return hashlib.sha256(value.encode("ascii")).hexdigest()

def issue(request_id,channel,client_id="", *, surface=None):
    if channel not in CHANNELS or (channel=="mcp_bridge")!=bool(client_id):return None
    # MCP attribution comes only from the authenticated grant. Native hooks
    # remain Copilot-only. Never accept a model-supplied agent label.
    if channel=="mcp_bridge":
        from .universal_security import CLIENT_SURFACES
        agent=CLIENT_SURFACES.get(surface)
        if agent not in ("copilot","codex","claude"):return None
    else:
        if surface is not None:return None
        agent="copilot"
    try:
        if str(UUID(request_id))!=request_id:return None
        path=db_path()
        if path is None or not path.is_file():return None
        expected="mcp_explicit" if channel=="mcp_bridge" else "vscode_chat_tool"
        now=time.time();challenge=secrets.token_urlsafe(32)
        with closing(connect(path)) as db, db:
            row=db.execute("""SELECT m.delivery_status FROM request_metrics m
                JOIN request_provenance p USING(request_id)
                WHERE m.request_id=? AND m.agent=? AND m.transport=?
                AND (? IS NULL OR p.client_surface=?)
                AND p.source_kind='agent_tool' AND m.reduction_estimate>0
                AND m.before_estimate-m.after_estimate=m.reduction_estimate
                AND m.fidelity_status='passed'""",(request_id,agent,expected,surface,surface)).fetchone()
            if not row:return None
            if channel=="native_hook":
                native=db.execute("SELECT reason FROM native_events WHERE request_id=?",(request_id,)).fetchone()
                if not native or native[0] not in ("replacement_prepared","transformed_prompt_replacement_prepared"):return None
                if row[0]!="payload_returned_to_client":return None
            elif row[0]!="mcp_tool_result_returned":return None
            db.execute("DELETE FROM delivery_handoffs WHERE emitted_at IS NULL AND expires_at<?",(now,))
            inserted=db.execute("""INSERT OR IGNORE INTO delivery_handoffs
                (request_id,channel,client_id,challenge_digest,expires_at,emitted_at)
                VALUES (?,?,?,?,?,NULL)""",(request_id,channel,client_id,digest(challenge),now+TTL)).rowcount
            db.execute("DELETE FROM delivery_handoffs WHERE rowid NOT IN (SELECT rowid FROM delivery_handoffs ORDER BY rowid DESC LIMIT ?)",(RETENTION,))
            if inserted!=1:return None
        return {"request_id":request_id,"challenge":challenge}
    except (OSError,ValueError,TypeError,AttributeError,sqlite3.Error):return None

def acknowledge(receipt,channel,client_id=""):
    if channel not in CHANNELS or (channel=="mcp_bridge")!=bool(client_id):return False
    try:
        receipt=HandoffReceipt.model_validate(receipt)
        request_id=str(receipt.request_id)
        path=db_path()
        if path is None or not path.is_file():return False
        with closing(connect(path)) as db, db:
            row=db.execute("""SELECT challenge_digest,expires_at,emitted_at
                FROM delivery_handoffs WHERE request_id=? AND channel=? AND client_id=?""",
                (request_id,channel,client_id)).fetchone()
            if not row or not hmac.compare_digest(row[0],digest(receipt.challenge)):return False
            if row[2] is not None:return True
            if row[1]<time.time():return False
            db.execute("""UPDATE delivery_handoffs SET emitted_at=?
                WHERE request_id=? AND channel=? AND client_id=? AND emitted_at IS NULL""",
                (datetime.now(timezone.utc).isoformat(),request_id,channel,client_id))
        return True
    except (OSError,ValueError,TypeError,sqlite3.Error):return False

def stage(item):
    """Distinguish recorded observations from actual transport handoff evidence."""
    if item.get("handoff_emitted_at"):
        return "adapter_output_emitted"
    if item.get("handoff_channel"):
        return "server_candidate_prepared"
    if item.get("native_reason") in ("replacement_prepared","transformed_prompt_replacement_prepared"):
        return "hook_replacement_prepared"
    if item.get("delivery_status")=="mcp_tool_result_returned":return "mcp_result_prepared"
    if item.get("delivery_status")=="observed_only":return "observed_only"
    if (item.get("reduction_estimate") or 0)>0:return "candidate_generated"
    return "no_reducing_candidate"


def handoff_state(request_id,client_id):
    """Read only matching retained MCP metadata; never expose the challenge."""
    try:
        path=db_path()
        if path is not None and path.is_file():
            with closing(connect(path)) as db:
                row=db.execute("SELECT emitted_at FROM delivery_handoffs WHERE request_id=? AND channel='mcp_bridge' AND client_id=?",(request_id,client_id)).fetchone()
            if row:
                return {"delivery_stage":"adapter_output_emitted" if row[0] else "server_candidate_prepared",
                        "handoff_emitted_at":row[0]}
    except (OSError,ValueError,sqlite3.Error):pass
    return {"delivery_stage":"mcp_result_prepared","handoff_emitted_at":None}
