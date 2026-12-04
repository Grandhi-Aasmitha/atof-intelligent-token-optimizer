"""Compatibility import; the canonical implementation lives in atof.mcp_server."""
from importlib import import_module as _import_module
import sys as _sys
_sys.modules[__name__] = _import_module("atof.mcp_server")
