"""Expose the New API provider's auth router at ``/api/plugins/forx-newapi-auth/``."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_TARGET = Path(__file__).resolve().parents[2] / "model-providers" / "newapi" / "dashboard" / "plugin_api.py"
_MOD_NAME = "forx_newapi_auth_delegate"

_mod = sys.modules.get(_MOD_NAME)
if _mod is None:
    _spec = importlib.util.spec_from_file_location(_MOD_NAME, _TARGET)
    if _spec is None or _spec.loader is None:
        raise ImportError(f"Unable to load New API dashboard router from {_TARGET}")
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules[_MOD_NAME] = _mod
    _spec.loader.exec_module(_mod)

router = _mod.router
