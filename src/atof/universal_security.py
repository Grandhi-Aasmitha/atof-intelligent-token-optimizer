"""Local-only workspace grants. Tokens are random and stored as hashes only.
Not a multi-tenant security boundary. The OS account owning this registry must
be trusted. Never place the registry in a repository or shared directory.
"""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import stat
import time
from .security_guard import EXTRA_SENSITIVE
from contextlib import closing

LIMIT = 300_000
EXTENSIONS = {".py", ".java", ".kt", ".js", ".ts", ".jsx", ".tsx", ".go", ".rs", ".cs", ".sql", ".md", ".txt", ".log", ".diff", ".patch", ".html", ".css", ".xml", ".rb", ".php", ".c", ".cpp", ".h"}
DENIED = re.compile(r"(?i)secret|credential|password|token|private[_-]?key|^config[._-]|^settings[._-]|^(?:node_modules|vendor|dist|build|target|private|__pycache__|venv|proc|sys|dev)$")
SENSITIVE = re.compile(r"(?i)-----BEGIN [^\n]*PRIVATE KEY-----|(?:password|api[_ -]?key|access[_ -]?token|secret)\s*[:=]\s*['\"]?\S+|authorization\s*:\s*bearer|gh[pousr]_[A-Za-z0-9]{20,}|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16}")
def contains_sensitive(value):
    return bool(SENSITIVE.search(value) or EXTRA_SENSITIVE.search(value))


TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
ID = re.compile(r"[a-zA-Z0-9_-]{1,64}")
CLIENT_SURFACES = {
    "vscode":"copilot", "intellij":"copilot", "eclipse":"copilot",
    "codex_cli":"codex", "codex_ide":"codex",
    "claude_code_cli":"claude", "claude_code_ide":"claude",
}


def normalize(relative):
    if not isinstance(relative, str) or not 1 <= len(relative) <= 1024:
        raise ValueError("Invalid relative path")
    p = relative.replace('\\', '/')
    parts = p.split('/')
    if any(not x or x in ('.', '..') or x.startswith('.') or x.endswith(('.', ' '))
           or DENIED.search(x) or re.fullmatch(r'(?i)(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]|CONIN\$|CONOUT\$)(?:\..*)?',x)
           or re.search(r'[\x00-\x1f:*?"<>|]', x) for x in parts):
        raise ValueError("Restricted path")
    if Path(p).suffix.lower() not in EXTENSIONS:
        raise ValueError("Unsupported extension")
    return p


def _plain(path, *, directory):
    s = path.lstat()
    if stat.S_ISLNK(s.st_mode) or getattr(s, 'st_file_attributes', 0) & 0x400:
        raise ValueError("Links and reparse points are denied")
    if not (stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode)):
        raise ValueError("Unexpected file type")
    if not directory and s.st_nlink != 1:
        raise ValueError("Hard-linked files are denied")
    return s


def _identity(s):
    return s.st_dev, s.st_ino


def locate(root, relative):
    root = Path(root)
    _plain(root, directory=True)
    if root.resolve(strict=True) != root:
        raise ValueError("Workspace root changed")
    current = root
    parts = normalize(relative).split('/')
    for i, segment in enumerate(parts):
        current = current / segment
        _plain(current, directory=i < len(parts)-1)
    if current.resolve(strict=True) != current:
        raise ValueError("Resolved path changed")
    return current


def read_approved(root, relative, root_id):
    root = Path(root)
    if _identity(_plain(root, directory=True)) != tuple(root_id):
        raise ValueError("Workspace identity changed")
    path = locate(root, relative)
    initial = _plain(path, directory=False)
    if initial.st_size > LIMIT:
        raise ValueError("File too large")
    # POSIX directory-fd traversal prevents a parent-directory symlink race.
    # Windows: reparse checks and identity verification before reading. Only
    # trusted, locally controlled workspaces are in scope for this prototype.
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    dirs = []
    fd = None
    try:
        if os.name != 'nt' and os.open in os.supports_dir_fd:
            dflags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            dirs.append(os.open(root, dflags))
            if _identity(os.fstat(dirs[0])) != tuple(root_id):
                raise ValueError("Workspace changed")
            parts = normalize(relative).split('/')
            for segment in parts[:-1]:
                dirs.append(os.open(segment, dflags, dir_fd=dirs[-1]))
            fd = os.open(parts[-1], flags, dir_fd=dirs[-1])
        else:
            fd = os.open(path, flags)
        opened = os.fstat(fd)
        if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or opened.st_size > LIMIT
                or _identity(opened) != _identity(initial)
                or _identity(opened) != _identity(_plain(locate(root, relative), directory=False))):
            raise ValueError("File identity changed")
        with os.fdopen(fd, 'rb') as stream:
            fd = None
            raw = stream.read(LIMIT + 1)
            final = os.fstat(stream.fileno())
        if len(raw) > LIMIT or final.st_size != opened.st_size or final.st_mtime_ns != opened.st_mtime_ns:
            raise ValueError("File changed or exceeds limit")
        text = raw.decode('utf-8', errors='strict')
        if not text.strip() or '\x00' in text or contains_sensitive(text):
            raise ValueError("Empty, binary or potentially sensitive evidence")
        return text
    finally:
        if fd is not None:
            os.close(fd)
        for d in reversed(dirs):
            os.close(d)


@dataclass(frozen=True)
class Grant:
    client_id: str
    ide: str
    root: Path
    root_id: tuple
    files: tuple

    @property
    def agent(self):
        return CLIENT_SURFACES.get(self.ide, "other")


class Registry:
    def __init__(self, path=None):
        if path is None:
            from .app_paths import universal_registry_path
            path = universal_registry_path()
        self.path = Path(path).expanduser()

    def connect(self):
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        if self.path.is_symlink() or self.path.parent.is_symlink():
            raise ValueError('Linked registry denied')
        if not self.path.exists():
            try:
                fd = os.open(self.path, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
                os.close(fd)
            except FileExistsError:
                pass
        if os.name != 'nt' and self.path.stat().st_mode & 0o077:
            raise PermissionError('Registry must be private (chmod 600)')
        conn = sqlite3.connect(self.path, timeout=5)
        conn.execute('CREATE TABLE IF NOT EXISTS grants (id TEXT PRIMARY KEY, ide TEXT NOT NULL, digest TEXT NOT NULL UNIQUE, root TEXT NOT NULL, root_id TEXT NOT NULL, files TEXT NOT NULL)')
        conn.execute('CREATE TABLE IF NOT EXISTS grant_expiry (id TEXT PRIMARY KEY, expires_at REAL NOT NULL)')
        conn.execute('CREATE TABLE IF NOT EXISTS activity (id INTEGER PRIMARY KEY, client_id TEXT NOT NULL, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, event TEXT NOT NULL, request_id TEXT, before_tokens INTEGER, after_tokens INTEGER, features TEXT NOT NULL, reason TEXT NOT NULL)')
        return conn

    def approve(self, client_id, ide, root, files, *, ttl_seconds=30*24*60*60):
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= 30*24*60*60:
            raise ValueError('Invalid credential lifetime')
        if not ID.fullmatch(client_id) or ide not in CLIENT_SURFACES:
            raise ValueError('Unsupported client')
        root = Path(root).expanduser().resolve(strict=True)
        if root == root.parent or root == Path.home().resolve():
            raise ValueError('Approve a specific project, not the drive or home directory')
        identity = _identity(_plain(root, directory=True))
        names = tuple(dict.fromkeys(normalize(x) for x in files))
        if not 1 <= len(names) <= 256:
            raise ValueError('Approve 1–256 explicit file paths')
        for x in names:
            locate(root, x)
        token = secrets.token_urlsafe(32)
        with closing(self.connect()) as db, db:
            db.execute('INSERT INTO grants VALUES (?,?,?,?,?,?)', (client_id, ide, hashlib.sha256(token.encode()).hexdigest(), str(root), json.dumps(identity), json.dumps(names)))
            db.execute('INSERT INTO grant_expiry VALUES (?,?)', (client_id, time.time()+ttl_seconds))
        return token

    def authenticate(self, header):
        if not isinstance(header,str) or not header.startswith('Bearer ') or not TOKEN.fullmatch(header[7:]):
            return None
        digest = hashlib.sha256(header[7:].encode()).hexdigest()
        with closing(self.connect()) as db:
            row = db.execute('SELECT g.id,g.ide,g.digest,g.root,g.root_id,g.files,e.expires_at FROM grants g LEFT JOIN grant_expiry e ON g.id=e.id WHERE g.digest=?', (digest,)).fetchone()
        if row and hmac.compare_digest(digest, row[2]) and (row[6] is None or row[6] > time.time()):
            return Grant(row[0],row[1],Path(row[3]),tuple(json.loads(row[4])),tuple(json.loads(row[5])))
        return None

    def revoke(self, client_id):
        with closing(self.connect()) as db, db:
            db.execute('DELETE FROM grant_expiry WHERE id=?',(client_id,))
            return db.execute('DELETE FROM grants WHERE id=?',(client_id,)).rowcount == 1

    def event(self, grant, event, *, request_id=None, before=None, after=None, features=(), reason=''):
        # Store only fixed server-produced metadata. No task, token, source or root.
        with closing(self.connect()) as db, db:
            # Serialize receipt deduplication with other registry writes.
            db.execute('BEGIN IMMEDIATE')
            if event == 'adapter_output_emitted' and db.execute('SELECT 1 FROM activity WHERE client_id=? AND event=? AND request_id=?',(grant.client_id,event,request_id)).fetchone():
                return
            db.execute('INSERT INTO activity(client_id,event,request_id,before_tokens,after_tokens,features,reason) VALUES (?,?,?,?,?,?,?)', (grant.client_id,event,request_id,before,after,json.dumps(list(features)),reason))
            db.execute('DELETE FROM activity WHERE id <= (SELECT coalesce(max(id),0)-2000 FROM activity)')

    def status(self):
        with closing(self.connect()) as db:
            clients = db.execute('SELECT id,ide FROM grants ORDER BY id').fetchall()
            activity = db.execute('SELECT client_id,at,event,request_id,before_tokens,after_tokens,features,reason FROM activity ORDER BY id DESC LIMIT 100').fetchall()
        return {'clients':[{'id':a,'ide':b,'surface':b,'agent':CLIENT_SURFACES.get(b,'other')} for a,b in clients], 'activity':[dict(client_id=a,timestamp=b,event=c,request_id=d,before_estimate=e,after_estimate=f,features=json.loads(g),reason=h) for a,b,c,d,e,f,g,h in activity], 'model_consumption_verified':False,'provider_savings_verified':False}


    def client_activity(self, client_id):
        """Bounded metadata for one currently authorized client, not a live session."""
        if not isinstance(client_id,str) or not ID.fullmatch(client_id):return None
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            client=db.execute("SELECT ide FROM grants WHERE id=?",(client_id,)).fetchone()
            if client is None:return None
            rows=db.execute("SELECT at,event,request_id,before_tokens,after_tokens,features,reason FROM activity WHERE client_id=? ORDER BY id DESC LIMIT 2000",(client_id,)).fetchall()
        def event(row):
            at,name,request,before,after,features,reason=row
            return {"timestamp":at,"event":name,"request_id":request,"before_estimate":before,"after_estimate":after,
                    "features":json.loads(features),"reason":reason}
        latest_outcome=next((event(r) for r in rows if r[1] in ("candidate_returned","original_returned","skipped")),None)
        candidate=next((event(r) for r in rows if r[1]=="candidate_returned" and type(r[3]) is int and type(r[4]) is int and r[3]>r[4]>=0),None)
        if candidate:
            candidate["saved_estimate"]=candidate["before_estimate"]-candidate["after_estimate"]
            candidate["reduction_pct"]=round(100*candidate["saved_estimate"]/candidate["before_estimate"],2)
            from .delivery_receipts import handoff_state
            candidate.update(handoff_state(candidate["request_id"],client_id))
        return {"client_id":client_id,"ide":client[0],"agent":CLIENT_SURFACES.get(client[0],"other"),"registered":True,
                "initialize_observed":any(r[1]=="initialize" for r in rows),
                "tools_list_observed":any(r[1]=="tools_list" for r in rows),
                "latest_event":event(rows[0]) if rows else None,
                "latest_outcome":latest_outcome,"latest_candidate":candidate,
                "retained_client_events":len(rows),"retained_skips":sum(r[1]=="skipped" for r in rows),
                "retention_limit":2000,"model_consumption_verified":False,"provider_savings_verified":False}

    def usage(self):
        """Global retained universal MCP evidence only, not billed model usage."""
        with closing(self.connect()) as db:
            # One consistent SQLite snapshot, bounded by the retained activity.
            db.execute("BEGIN")
            counts = db.execute("""SELECT count(*), min(at) FROM activity""").fetchone()
            windows = {}
            for name, period in (("five_hours","-5 hours"),("one_day","-24 hours"),("seven_days","-7 days"),("thirty_days","-30 days")):
                n, before, after = db.execute("""SELECT count(*),sum(before_tokens),sum(after_tokens)
                    FROM activity WHERE event='candidate_returned'
                    AND typeof(before_tokens)='integer' AND typeof(after_tokens)='integer'
                    AND before_tokens>after_tokens AND after_tokens>=0
                    AND at>=datetime('now',?) AND at<=CURRENT_TIMESTAMP""",(period,)).fetchone()
                skipped=db.execute("SELECT count(*) FROM activity WHERE event='skipped' AND at>=datetime('now',?) AND at<=CURRENT_TIMESTAMP",(period,)).fetchone()[0]
                windows[name]={"requests":n,"skipped":skipped,"before":before,"after":after,
                    "saved":before-after if n else None,
                    "reduction_pct":round(100*(before-after)/before,2) if n and before else None}
            latest = db.execute("""SELECT at,before_tokens,after_tokens,features
                FROM activity WHERE event='candidate_returned'
                AND typeof(before_tokens)='integer' AND typeof(after_tokens)='integer'
                AND before_tokens>after_tokens AND after_tokens>=0 ORDER BY id DESC LIMIT 1""").fetchone()
            return {"measurement":"retained_universal_mcp_context_estimate",
                    "scope":"all_local_universal_clients","retention_limit":2000,
                    "retained_events":counts[0],"oldest_retained_at":counts[1],
                    "windows":windows,
                    "latest":({"at":latest[0],"before":latest[1],"after":latest[2],
                               "saved":latest[1]-latest[2],"reduction_pct":round(100*(latest[1]-latest[2])/latest[1],2),
                               "features":json.loads(latest[3])} if latest else None),
                    "provider_savings_verified":False,"provider_quota_available":False}
