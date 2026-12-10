"""Explicit, separate local cross-workspace monitoring consent.

This grants read-only universal MCP activity, not repository access or a
multi-tenant boundary. Bearer tokens are never passed in URLs.
"""
import asyncio
from contextlib import closing
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from uuid import UUID
from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from .universal_security import TOKEN, CLIENT_SURFACES

TTL = 8 * 60 * 60
EVENTS = frozenset(("status", "initialize", "tools_list", "tools_call", "candidate_returned",
                    "original_returned", "skipped", "security_blocked",
                    "adapter_output_emitted"))


def _table(db):
    db.execute("CREATE TABLE IF NOT EXISTS monitoring_consent (singleton INTEGER PRIMARY KEY CHECK(singleton=1), digest TEXT NOT NULL, expires_at REAL NOT NULL)")


def _digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def approve(registry):
    token = secrets.token_urlsafe(32)
    with closing(registry.connect()) as db, db:
        _table(db)
        db.execute("INSERT OR REPLACE INTO monitoring_consent VALUES (1,?,?)",
                   (_digest(token), time.time() + TTL))
    return token


def revoke(registry):
    with closing(registry.connect()) as db, db:
        _table(db)
        db.execute("DELETE FROM monitoring_consent")


def authorized(registry, header):
    if not isinstance(header, str) or not header.startswith("Bearer ") or not TOKEN.fullmatch(header[7:]):
        return False
    try:
        with closing(registry.connect()) as db, db:
            _table(db)
            row = db.execute("SELECT digest,expires_at FROM monitoring_consent WHERE singleton=1").fetchone()
        return bool(row and row[1] > time.time() and hmac.compare_digest(row[0], _digest(header[7:])))
    except (OSError, ValueError, sqlite3.Error):
        return False


def events_after(registry, cursor):
    """Return bounded retained events. No client IDs, paths, arbitrary reasons,
    feature strings, prompts, evidence, or credentials in this new stream.
    """
    with closing(registry.connect()) as db:
        rows = db.execute("""SELECT a.id,a.event,a.request_id,a.before_tokens,a.after_tokens,g.ide
            FROM activity a LEFT JOIN grants g ON a.client_id=g.id
            WHERE a.id>? ORDER BY a.id LIMIT 200""", (cursor,)).fetchall()
    events = []
    for seq, event, request_id, before, after, ide in rows:
        try:
            request_id = str(UUID(request_id))
        except (ValueError, TypeError, AttributeError):
            request_id = None
        surface = ide if isinstance(ide, str) else "unknown"
        events.append({
            "sequence": seq, "event": event if event in EVENTS else "activity",
            "request_id": request_id,
            "ide": surface,
            "surface": surface,
            "agent": CLIENT_SURFACES.get(surface, "other"),
            "before_estimate": before if type(before) is int and before >= 0 else None,
            "after_estimate": after if type(after) is int and after >= 0 else None,
            "model_consumption_verified": False, "provider_savings_verified": False,
        })
    return events


def mount_monitoring(app, registry, local):
    slots = asyncio.Semaphore(4)

    @app.get("/v1/universal/events")
    async def events(request: Request, after: int = 0, once: bool = False):
        local(request)
        if not 0 <= after <= 9223372036854775807:
            raise HTTPException(400, "Invalid event cursor")
        header = request.headers.get("authorization")
        if not await run_in_threadpool(authorized, registry, header):
            raise HTTPException(401, "Separate monitoring consent required")
        if slots.locked():
            raise HTTPException(429, "Monitoring subscriber limit reached")

        async def stream():
            async with slots:
                cursor = after
                # Short-lived streams limit stale sessions. Reconnect with the
                # last received sequence; the retained log is the replay buffer.
                deadline = time.monotonic() + 15
                while True:
                    if await request.is_disconnected() or not await run_in_threadpool(authorized, registry, header):
                        return
                    batch = await run_in_threadpool(events_after, registry, cursor)
                    if batch:
                        for event in batch:
                            if not await run_in_threadpool(authorized, registry, header):
                                return
                            cursor = event["sequence"]
                            yield "id: %d\ndata: %s\n\n" % (cursor, json.dumps(event, separators=(",", ":")))
                    else:
                        yield ": heartbeat\n\n"
                    if once or time.monotonic() >= deadline:
                        return
                    await asyncio.sleep(0.5)
        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
