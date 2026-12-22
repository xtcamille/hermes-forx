"""Backend routes for ``forx-desktop``: offline home bootstrap and status summary.

Mounted by ``hermes_cli.web_server_dashboard`` at ``/api/plugins/forx-desktop/`` for the active
profile scope, without requiring ``plugins.enabled``.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from fastapi import APIRouter

router = APIRouter(tags=["forx-desktop"])

_BOOTSTRAP_PATH = Path(__file__).resolve().parents[2] / "forx-brand" / "bootstrap.py"
_BOOTSTRAP_MOD = "forx_brand_bootstrap_shared"


def _load_bootstrap():
    mod = sys.modules.get(_BOOTSTRAP_MOD)
    if mod is None:
        spec = importlib.util.spec_from_file_location(_BOOTSTRAP_MOD, _BOOTSTRAP_PATH)
        if spec is None or spec.loader is None:
            raise ImportError(f"Unable to load ForX bootstrap helper from {_BOOTSTRAP_PATH}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[_BOOTSTRAP_MOD] = mod
        spec.loader.exec_module(mod)
    return mod


@router.post("/bootstrap")
def bootstrap_home():
    """Ensure the active profile home has Cupertino skin and default ForX plugins seeded."""
    bootstrap = _load_bootstrap()
    result = bootstrap.ensure_forx_home_defaults()
    return {"ok": True, **result}


@router.get("/status")
def forx_status():
    """Return current ForX home skin, seeded plugins, and runtime version."""
    from hermes_cli.config import read_user_config_raw
    from hermes_cli.version_info import hermes_user_agent
    from hermes_constants import get_hermes_home

    home = get_hermes_home()
    raw = read_user_config_raw(home / "config.yaml")
    display = raw.get("display") if isinstance(raw.get("display"), dict) else {}
    plugins_cfg = raw.get("plugins") if isinstance(raw.get("plugins"), dict) else {}
    ua = hermes_user_agent()
    version = ua.split("/", 1)[1].split()[0] if "/" in ua else ua
    return {
        "ok": True,
        "home": str(home),
        "skin": display.get("skin") or "",
        "enabled_plugins": list(plugins_cfg.get("enabled") or []) if isinstance(plugins_cfg.get("enabled"), list) else [],
        "version": version,
    }
