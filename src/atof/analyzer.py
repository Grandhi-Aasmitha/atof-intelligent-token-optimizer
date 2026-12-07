"""Deterministic request analysis. Intent is not authorization or evidence."""
import re
from dataclasses import dataclass, field
from .legacy.tokens import estimate_text
from .models import OptimizeRequest

@dataclass(frozen=True)
class Analysis:
    intent: str
    evidence_types: frozenset[str]
    supplied_slots: frozenset[str] = frozenset()
    requested_slots: frozenset[str] = frozenset()
    estimated_slots: dict[str, int] = field(default_factory=dict)
    preservation_required: bool = False
    complexity: str = 'small'

SLOT_KIND = {'files':'source', 'diff':'diff', 'test_output':'test',
             'error_output':'error', 'context':'context', 'tool_output':'tool'}
_EXPLAIN = re.compile(r'\b(explain|understand|describe|review|what does|how does)\b', re.I)
_DEBUG = re.compile(r'\b(fix|debug|error|exception|fail(?:ed|ing|ure)?|traceback|broken)\b', re.I)
_TEST = re.compile(r'\b(tests?|pytest|unittest|junit|maven)\b', re.I)
_HINTS = {
    'diff': re.compile(r'diff --git |\b(?:git diff|review (?:the |my )?diff|pull request diff)\b', re.I),
    'error_output': re.compile(r'Traceback \(most recent call last\)|\b[A-Za-z_][\w.]*(?:Error|Exception):|\b(?:error log|stack trace|traceback)\b', re.I),
    'test_output': re.compile(r'\b(?:FAILED|tests? (?:failed|failing|failures?)|failing (?:unit )?tests?|test failures?|test log)\b', re.I),
    'files': re.compile(r'\b(?:source files?|repository|codebase)\b', re.I),
    'context': re.compile(r'\b(?:attached report|supplied context)\b', re.I),
    'tool_output': re.compile(r'\b(?:tool output|command output|terminal output)\b', re.I),
}

# Conservative explicit lossless reproduction requests. No inference of
# permission from task language; normal "do not modify files" is not a match.
_EXACT = re.compile(r"\b(?:verbatim|byte[- ]for[- ]byte|word[- ]for[- ]word|exact reproduction|without (?:omitting|truncating|summarizing|compressing)|do not (?:omit|truncate|summari[sz]e|compress)|(?:show|print|return|copy|reproduce|provide|display)\s+(?:the\s+)?(?:entire|full|raw|original|exact|unmodified)\s+(?:log|logs|output|file|files|source|code|diff|context|text|content|stack trace))\b",re.I)

def analyze(request: OptimizeRequest) -> Analysis:
    text = request.task
    intent = ('debugging' if _DEBUG.search(text) else 'explanation' if _EXPLAIN.search(text)
              else 'test_execution' if _TEST.search(text) else 'general')
    supplied = frozenset(slot for slot in SLOT_KIND
                         if (request.files if slot == 'files' else getattr(request, slot).strip()))
    hinted = frozenset(slot for slot, pattern in _HINTS.items() if pattern.search(text))
    counts={slot:estimate_text("\n\n".join(f"# {f.path}\n{f.content}" for f in request.files)
                               if slot=="files" else getattr(request,slot)) for slot in supplied}
    total=sum(counts.values())
    complexity="large" if total>16000 or len(request.files)>50 else "medium" if total>2000 or len(request.files)>10 else "small"
    return Analysis(intent, frozenset(SLOT_KIND[s] for s in supplied | hinted), supplied, hinted,
                    counts,bool(_EXACT.search(text)),complexity)
