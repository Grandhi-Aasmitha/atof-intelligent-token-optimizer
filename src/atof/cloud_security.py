"""Phase 14 cloud pilot authorization and optional ephemeral receipts.

Credentials are provisioned by an operator, not by a public registration API.
No tenant boundary, identity federation or durable audit is implied.
"""
from dataclasses import dataclass
import hashlib
import hmac
import json
import re
import time
from threading import Lock
from uuid import UUID
from .security_guard import unique_json_pairs

TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
CLIENT = re.compile(r"[a-zA-Z0-9_-]{1,64}")
DIGEST = re.compile(r"[a-f0-9]{64}")
SCOPES = frozenset(("read", "optimize", "compare", "receipt"))
MAX_CLIENTS = 1000


@dataclass(frozen=True)
class Principal:
    id: str
    digest: str
    scopes: frozenset
    expires_at: int | None


def credentials(token=None, config=None):
    """Explicit configuration: either legacy pilot or scoped digest registry."""
    if token is not None and config is not None:
        raise ValueError("Choose one cloud credential configuration")
    if config is None:
        if not isinstance(token, str) or not TOKEN.fullmatch(token):
            raise ValueError("Private cloud pilot credential required")
        return (Principal("legacy-pilot", hashlib.sha256(token.encode()).hexdigest(), SCOPES, None),)
    if not isinstance(config, str) or len(config) > 256000:
        raise ValueError("Invalid cloud client configuration")
    try:
        data = json.loads(config, object_pairs_hook=unique_json_pairs)
        if not isinstance(data, list) or not 1 <= len(data) <= MAX_CLIENTS:
            raise ValueError()
        result = []
        for row in data:
            if not isinstance(row, dict) or set(row) != {"id", "sha256", "scopes", "expires_at"}:
                raise ValueError()
            ident, digest, scopes, expires = (row[k] for k in ("id","sha256","scopes","expires_at"))
            if (not isinstance(ident,str) or not CLIENT.fullmatch(ident)
                or not isinstance(digest,str) or not DIGEST.fullmatch(digest)
                or not isinstance(scopes,list) or not scopes or not all(isinstance(s,str) and s in SCOPES for s in scopes)
                or len(scopes)!=len(set(scopes))
                or type(expires) is not int or expires <= 0):
                raise ValueError()
            result.append(Principal(ident,digest,frozenset(scopes),expires))
        if len({p.id for p in result}) != len(result) or len({p.digest for p in result}) != len(result):
            raise ValueError()
        return tuple(result)
    except (ValueError,TypeError,RecursionError):
        raise ValueError("Invalid cloud client configuration") from None


def authenticate(principals, header, now=None):
    token = header[7:] if isinstance(header,str) and header.startswith("Bearer ") else ""
    if not TOKEN.fullmatch(token):
        return None
    digest = hashlib.sha256(token.encode()).hexdigest()
    now = time.time() if now is None else now
    match = None
    for p in principals:
        if hmac.compare_digest(digest,p.digest) and (p.expires_at is None or p.expires_at > now):
            match = p
    return match


class Receipts:
    """Opt-in per-process, bounded, metadata-only candidate emission records."""
    def __init__(self, limit=2000, ttl=600, clock=time.monotonic):
        self.limit,self.ttl,self.clock=limit,ttl,clock
        self.lock=Lock()
        self.rows={}

    def _purge(self):
        now=self.clock()
        for key,row in list(self.rows.items()):
            if row["expires"] <= now:
                del self.rows[key]

    def add(self, principal, result):
        with self.lock:
            self._purge()
            if len(self.rows)>=self.limit:
                del self.rows[next(iter(self.rows))]
            self.rows[result["request_id"]] = {
                "owner":principal.id, "expires":self.clock()+self.ttl,
                "before":result["original_estimated_tokens"],
                "after":result["optimized_estimated_tokens"],
                "features":tuple(result["executed_features"]), "emitted":False,
            }

    def acknowledge(self, principal, request_id):
        try:
            if str(UUID(request_id)) != request_id:
                return False
        except (ValueError,TypeError,AttributeError):
            return False
        with self.lock:
            self._purge()
            row=self.rows.get(request_id)
            if not row or row["owner"]!=principal.id:
                return False
            row["emitted"]=True
            return True

    def summary(self, principal):
        with self.lock:
            self._purge()
            rows=[r for r in self.rows.values() if r["owner"]==principal.id]
            return {"retained_candidates":len(rows), "adapter_reported_emissions":sum(r["emitted"] for r in rows),
                    "estimated_tokens_removed":sum(r["before"]-r["after"] for r in rows),
                    "scope":"opt_in_ephemeral_current_process_candidates_only",
                    "model_consumption_verified":False,"provider_savings_verified":False}
