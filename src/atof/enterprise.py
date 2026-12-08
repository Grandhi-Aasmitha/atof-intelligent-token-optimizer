"""Single-tenant enterprise pilot control plane, separate from local MCP.

Only aggregate estimates; no prompts, files, hostnames, Copilot credentials
or model requests. TLS is mandatory for every non-health request.
"""
import argparse
from contextlib import closing
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import ssl
import time
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
import httpx
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator
from .enterprise_policy import LEASE_SECONDS, store_lease

TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
DEVICE = re.compile(r"[0-9a-f]{32}")
DEVICE_TTL = 30 * 86400
MAX_DEVICES = 1000
REPORT_TTL = 86400
MAX_TOKENS = 10**10


def digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def bearer(request):
    value = request.headers.get("authorization", "")
    token = value[7:] if value.startswith("Bearer ") else ""
    if not TOKEN.fullmatch(token):
        raise HTTPException(401, "Credential required")
    return digest(token)


class PolicyChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: StrictInt = Field(ge=1, le=2**31-1)
    enabled: StrictBool
    telemetry: StrictBool


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total_requests: StrictInt = Field(ge=0, le=200)
    candidate_requests: StrictInt = Field(ge=0, le=200)
    estimated_original_tokens: StrictInt = Field(ge=0, le=MAX_TOKENS)
    estimated_optimized_tokens: StrictInt = Field(ge=0, le=MAX_TOKENS)

    @model_validator(mode="after")
    def consistent(self):
        if self.candidate_requests > self.total_requests:
            raise ValueError("Invalid request counts")
        if self.estimated_optimized_tokens > self.estimated_original_tokens:
            raise ValueError("Invalid token estimates")
        if not self.candidate_requests and (self.estimated_original_tokens or self.estimated_optimized_tokens):
            raise ValueError("Estimates require candidates")
        return self


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_symlink():
            raise ValueError("Linked database denied")
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        except FileExistsError:
            pass
        if not self.path.is_file() or (os.name != "nt" and self.path.stat().st_mode & 0o077):
            raise PermissionError("Private enterprise database required")
        with closing(self.connect()) as db, db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS policy (
                id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL,
                enabled INTEGER NOT NULL, telemetry INTEGER NOT NULL);
            INSERT OR IGNORE INTO policy VALUES (1,1,0,0);
            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY, digest TEXT NOT NULL UNIQUE, expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS reports (
                device TEXT PRIMARY KEY, received REAL NOT NULL, total INTEGER NOT NULL,
                candidates INTEGER NOT NULL, original INTEGER NOT NULL, optimized INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY, at REAL NOT NULL, action TEXT NOT NULL,
                device TEXT, revision INTEGER);
            """)

    def connect(self):
        return sqlite3.connect(self.path, timeout=5)

    @staticmethod
    def audit(db, action, device=None, revision=None):
        db.execute("INSERT INTO audit(at,action,device,revision) VALUES (?,?,?,?)",
                   (time.time(), action, device, revision))
        db.execute("DELETE FROM audit WHERE id <= (SELECT coalesce(max(id),0)-2000 FROM audit)")

    @staticmethod
    def cleanup(db):
        now = time.time()
        db.execute("DELETE FROM devices WHERE expires<=?", (now,))
        db.execute("DELETE FROM reports WHERE received<=? OR device NOT IN (SELECT id FROM devices)",
                   (now - REPORT_TTL,))

    @staticmethod
    def policy(db):
        revision, enabled, telemetry = db.execute(
            "SELECT revision,enabled,telemetry FROM policy WHERE id=1").fetchone()
        return {"revision": revision, "enabled": bool(enabled), "telemetry": bool(telemetry)}

    @staticmethod
    def device(db, token_digest):
        row = db.execute("SELECT id,digest FROM devices WHERE digest=? AND expires>?",
                         (token_digest, time.time())).fetchone()
        if not row or not hmac.compare_digest(row[1], token_digest):
            raise HTTPException(401, "Invalid or expired device credential")
        return row[0]


def create_app(path, admin_token):
    if not isinstance(admin_token, str) or not TOKEN.fullmatch(admin_token):
        raise ValueError("Generate a private 43-character enterprise admin credential")
    admin_digest = digest(admin_token)
    store = Store(path)
    app = FastAPI(title="ATOF Enterprise Pilot", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def boundary(request, call_next):
        if request.url.path != "/health":
            if request.url.scheme != "https" or request.headers.get("origin"):
                return JSONResponse({"detail": "Direct TLS and non-browser client required"}, status_code=403)
            # All write bodies in this API are tiny, fixed-schema JSON.
            if request.method in ("POST", "PUT"):
                try:
                    length = int(request.headers.get("content-length", "-1"))
                except ValueError:
                    length = -1
                if not 0 <= length <= 4096 or request.headers.get("transfer-encoding"):
                    return JSONResponse({"detail": "Bounded Content-Length required"}, status_code=413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(sqlite3.Error)
    async def unavailable(request, exc):
        return JSONResponse({"detail": "Enterprise store unavailable"}, status_code=503)

    def admin(request):
        if not hmac.compare_digest(bearer(request), admin_digest):
            raise HTTPException(403, "Administrator credential required")

    @app.get("/health")
    def health():
        return {"status": "ok", "scope": "enterprise_control_plane"}

    @app.post("/v1/admin/devices")
    def enroll(request: Request):
        admin(request)
        device, token = secrets.token_hex(16), secrets.token_urlsafe(32)
        expires = int(time.time()) + DEVICE_TTL
        with closing(store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            store.cleanup(db)
            if db.execute("SELECT count(*) FROM devices").fetchone()[0] >= MAX_DEVICES:
                raise HTTPException(409, "Device capacity reached")
            db.execute("INSERT INTO devices VALUES (?,?,?)", (device, digest(token), expires))
            store.audit(db, "device_enrolled", device)
        return {"device_id": device, "credential": token, "expires_at": expires}

    @app.delete("/v1/admin/devices/{device}")
    def revoke(device: str, request: Request):
        admin(request)
        if not DEVICE.fullmatch(device):
            raise HTTPException(400, "Invalid device identifier")
        with closing(store.connect()) as db, db:
            if not db.execute("DELETE FROM devices WHERE id=?", (device,)).rowcount:
                raise HTTPException(404, "Device not found")
            db.execute("DELETE FROM reports WHERE device=?", (device,))
            store.audit(db, "device_revoked", device)
        return {"revoked": True}

    @app.put("/v1/admin/policy")
    def change(value: PolicyChange, request: Request):
        admin(request)
        with closing(store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("""UPDATE policy SET revision=revision+1, enabled=?,telemetry=?
                WHERE id=1 AND revision=?""", (int(value.enabled), int(value.telemetry),
                                               value.expected_revision)).rowcount:
                raise HTTPException(409, "Policy revision conflict")
            if not value.telemetry:
                db.execute("DELETE FROM reports")
            policy = store.policy(db)
            store.audit(db, "policy_changed", revision=policy["revision"])
        return policy

    @app.get("/v1/device/policy")
    def get_policy(request: Request):
        with closing(store.connect()) as db, db:
            db.execute("BEGIN")
            store.device(db, bearer(request))
            policy = store.policy(db)
        return {**policy, "expires_at": int(time.time()) + LEASE_SECONDS}

    @app.post("/v1/device/report")
    def report(value: Report, request: Request):
        with closing(store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            device = store.device(db, bearer(request))
            if not store.policy(db)["telemetry"]:
                raise HTTPException(403, "Telemetry not authorized")
            store.cleanup(db)
            previous = db.execute("SELECT received FROM reports WHERE device=?", (device,)).fetchone()
            now = time.time()
            if previous and now - previous[0] < 10:
                raise HTTPException(429, "Snapshot rate limit")
            db.execute("INSERT OR REPLACE INTO reports VALUES (?,?,?,?,?,?)",
                       (device, now, value.total_requests, value.candidate_requests,
                        value.estimated_original_tokens, value.estimated_optimized_tokens))
        return {"accepted": True, "provider_savings_verified": False}

    @app.get("/v1/admin/status")
    def status(request: Request):
        admin(request)
        with closing(store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            store.cleanup(db)
            devices = [{"device_id": row[0], "expires_at": row[1]} for row in
                       db.execute("SELECT id,expires FROM devices ORDER BY id")]
            reports = [{"device_id": row[0], "received_at": row[1],
                        "total_requests": row[2], "candidate_requests": row[3],
                        "estimated_original_tokens": row[4], "estimated_optimized_tokens": row[5]}
                       for row in db.execute("SELECT * FROM reports ORDER BY device")]
            audit = [{"at": row[0], "action": row[1], "device_id": row[2], "revision": row[3]}
                     for row in db.execute("SELECT at,action,device,revision FROM audit ORDER BY id DESC LIMIT 100")]
            return {"policy": store.policy(db), "devices": devices, "latest_snapshots": reports,
                    "audit": audit, "scope": "latest_at_most_200_local_records_per_device",
                    "model_consumption_verified": False, "provider_savings_verified": False}

    return app


def origin(value):
    u = urlsplit(value)
    if u.scheme != "https" or not u.hostname or u.username or u.password or u.path not in ("", "/") or u.query or u.fragment:
        raise ValueError("Use a direct HTTPS origin without credentials or path")
    return value.rstrip("/")


def client(url, token, ca=None):
    if not TOKEN.fullmatch(token or ""):
        raise ValueError("Private credential environment variable required")
    return httpx.Client(base_url=origin(url), headers={"Authorization": "Bearer " + token},
                        verify=ssl.create_default_context(cafile=ca), trust_env=False,
                        follow_redirects=False, timeout=10)


def sync(http, lease_path, telemetry=False):
    response = http.get("/v1/device/policy")
    response.raise_for_status()
    policy = response.json()
    store_lease(lease_path, policy)
    if telemetry and policy["telemetry"]:
        from .analytics import summary
        data = summary()
        if data["enabled"]:
            report = Report(total_requests=data["total_requests"],
                            candidate_requests=data["candidate_requests"],
                            estimated_original_tokens=data["estimated_original_tokens"] or 0,
                            estimated_optimized_tokens=data["estimated_optimized_tokens"] or 0)
            result = http.post("/v1/device/report", json=report.model_dump())
            result.raise_for_status()
    return {"revision": policy["revision"], "enabled": policy["enabled"],
            "telemetry_authorized": policy["telemetry"]}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("generate-credential")
    serve = sub.add_parser("serve")
    serve.add_argument("--db", required=True)
    serve.add_argument("--cert", required=True)
    serve.add_argument("--key", required=True)
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8443)
    for name in ("status", "enroll", "revoke", "policy", "sync"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--url", required=True)
        cmd.add_argument("--ca")
        if name == "revoke":
            cmd.add_argument("--device", required=True)
        elif name == "policy":
            cmd.add_argument("--revision", type=int, required=True)
            cmd.add_argument("--enabled", choices=("on", "off"), required=True)
            cmd.add_argument("--telemetry", choices=("on", "off"), required=True)
        elif name == "sync":
            cmd.add_argument("--lease", required=True)
            cmd.add_argument("--telemetry", action="store_true")
            cmd.add_argument("--watch", action="store_true")
    args = p.parse_args(argv)
    try:
        if args.command == "generate-credential":
            print(secrets.token_urlsafe(32))
            return 0
        if args.command == "serve":
            import uvicorn
            app = create_app(args.db, os.environ.get("ATOF_ENTERPRISE_ADMIN_TOKEN"))
            uvicorn.run(app, host=args.host, port=args.port, ssl_certfile=args.cert,
                        ssl_keyfile=args.key, proxy_headers=False, access_log=False,
                        limit_concurrency=64, timeout_keep_alive=5)
            return 0
        token = os.environ.get("ATOF_ENTERPRISE_DEVICE_TOKEN" if args.command == "sync"
                               else "ATOF_ENTERPRISE_ADMIN_TOKEN")
        with client(args.url, token, args.ca) as http:
            if args.command == "sync":
                while True:
                    try:
                        print(json.dumps(sync(http, args.lease, args.telemetry)), flush=True)
                    except (httpx.HTTPError, OSError, ValueError):
                        if not args.watch:
                            raise
                        print("Enterprise sync unavailable; existing lease expires automatically.", flush=True)
                    if not args.watch:
                        return 0
                    time.sleep(30)
            if args.command == "status":
                response = http.get("/v1/admin/status")
            elif args.command == "enroll":
                response = http.post("/v1/admin/devices", content=b"")
            elif args.command == "revoke":
                if not DEVICE.fullmatch(args.device):
                    raise ValueError("Invalid device ID")
                response = http.delete("/v1/admin/devices/" + args.device)
            else:
                response = http.put("/v1/admin/policy", json={
                    "expected_revision": args.revision, "enabled": args.enabled == "on",
                    "telemetry": args.telemetry == "on"})
            response.raise_for_status()
            print(json.dumps(response.json(), indent=2))
        return 0
    except (OSError, ValueError, sqlite3.Error, httpx.HTTPError):
        print("Enterprise operation failed; check TLS, authorization, policy revision and configuration.")
        return 1
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
