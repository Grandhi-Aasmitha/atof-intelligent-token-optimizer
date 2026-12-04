"""Compatibility import; the canonical implementation lives in atof.agent_capabilities."""
from importlib import import_module as _import_module
import sys as _sys
_sys.modules[__name__] = _import_module("atof.agent_capabilities")
