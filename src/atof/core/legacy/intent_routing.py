"""Compatibility import; the canonical implementation lives in atof.legacy.intent_routing."""
from importlib import import_module as _import_module
import sys as _sys
_sys.modules[__name__] = _import_module("atof.legacy.intent_routing")
