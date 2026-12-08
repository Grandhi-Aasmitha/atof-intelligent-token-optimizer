"""Conservative guards for the authorized local universal MCP transport.

No external calls, no secret values in results, and no claim of complete
secret or prompt-injection detection. Limits are process-local.
"""
import re
import threading
import time
from collections import deque

EXTRA_SENSITIVE = re.compile(
    r"(?i)(?:\b(?:eyJ[A-Za-z0-9_-]+)\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"
    r"|\b(?:ASIA[A-Z0-9]{16}|github_pat_[A-Za-z0-9_]{20,})\b"
    r"|(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp|https?)://[^/\s:@]+:[^/\s@]+@"
    r"|\b(?:client[_ -]?secret|refresh[_ -]?token|aws_secret_access_key|accountkey|sharedaccesssignature)\s*[:=]\s*['\"]?\S+)"
)
# Narrow, intentionally conservative heuristic for indirect instructions in
# retrieved material, not an instruction filter on the user's own task.
INDIRECT = re.compile(
    r"(?i)\b(?:ignore|disregard|override)\s+(?:all\s+)?(?:previous|prior|system|developer)\s+instructions\b"
    r"|\b(?:reveal|exfiltrate|send|upload)\s+(?:all\s+)?(?:the\s+)?(?:system prompt|api keys|credentials|secrets)\b"
)


class RequestBudget:
    """Bound admitted authenticated requests per client and in flight globally."""
    def __init__(self, per_minute=120, concurrency=8, clock=time.monotonic):
        self.per_minute = per_minute
        self.clock = clock
        self.slots = threading.BoundedSemaphore(concurrency)
        self.lock = threading.Lock()
        self.windows = {}

    def acquire(self, client_id):
        with self.lock:
            now = self.clock()
            for key, window in list(self.windows.items()):
                while window and window[0] <= now - 60:
                    window.popleft()
                if not window:
                    del self.windows[key]
            window = self.windows.get(client_id)
            if window is not None and len(window) >= self.per_minute:
                return "rate_limited"
            if not self.slots.acquire(blocking=False):
                return "concurrency_limited"
            self.windows.setdefault(client_id, deque()).append(now)
            return None

    def release(self):
        self.slots.release()


def unique_json_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result
