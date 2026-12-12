"""Conservative user-prose adapter for the existing core.prompt feature.

Adapted from the leading courtesy opener rule in the user-supplied
adaptive-token-optimization-framework-feature-core-token-optimization.zip,
src/atof/prompt_optimizer.py. MIT notice: docs/CONSOLIDATED_ATOF_NOTICE.txt.
Only the smallest auditable subset: no deduplication, arbitrary
paraphrasing, source edits or model calls.
"""
import re
from .legacy.tokens import estimate_text
from .universal_security import contains_sensitive
from .security_guard import INDIRECT

_OPENERS = re.compile(
    r"\A(?:i would like you to|i'd like you to|i want you to|could you please|"
    r"can you please|would you please|please kindly|kindly|please) +"
    r"(?=(?:explain|analyze|analyse|describe|review|identify|compare|implement|fix|debug|write|create|add|update|check|validate|investigate|refactor|test) +[A-Za-z0-9])",
    re.I)
_UNCERTAIN = re.compile(
    r"\b(?:maybe|somehow|whatever|etc|and so on|verbatim|literal(?:ly)?|exact(?:ly)?|"
    r"word[- ]for[- ]word|case[- ]sensitive|character[- ]for[- ]character|"
    r"following (?:text|sentence|phrase|passage|document|report|log|message|data|line)|"
    r"(?:sentence|phrase|quotation|poem|lyrics|wording|transcript|whitespace|indentation|punctuation|regex|regular expression)|"
    r"repeat|twice|again|without (?:omitting|truncating|summarizing|compressing))\b", re.I)
_STRUCTURED = re.compile(r'[\r\n\x00\x60"<>{}\[\]\\/\u201c\u201d\u2018\u2019:]')
_CONSTRAINT = re.compile(r"\b(?:not|no|never|none|nothing|without|cannot|can't|don't|must|should|shall|only|always|except|unless|required|avoid|keep|preserve|\d[\w.]*)\b", re.I)


def compact_user_prompt(prompt):
    if (not isinstance(prompt,str) or len(prompt)>20000 or estimate_text(prompt)<24
            or _STRUCTURED.search(prompt) or _UNCERTAIN.search(prompt)
            or contains_sensitive(prompt) or INDIRECT.search(prompt)):
        return None
    match=_OPENERS.match(prompt)
    if not match:
        return None
    candidate=prompt[match.end():]
    # Every retained instruction is byte-identical, including constraints.
    if prompt != match.group() + candidate:
        return None
    if [m.group().casefold() for m in _CONSTRAINT.finditer(prompt)] != [m.group().casefold() for m in _CONSTRAINT.finditer(candidate)]:
        return None
    if estimate_text(prompt)-estimate_text(candidate)<2:
        return None
    return candidate
