"""Dashboard routes for the New API provider plugin: account login, status and logout.

Mounted by the dashboard under ``/api/plugins/newapi-provider/``; the request already runs in
the owning profile's home and secret scope, so the handlers are plain synchronous functions.
Ported from the fork's ``hermes_cli.web_routers.oauth`` lattice endpoints.
"""
from __future__ import annotations

import hashlib
import importlib.util
import logging
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
from fastapi import APIRouter
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(tags=["newapi-provider"])

# The dashboard loads this file standalone, so the sibling auth module is imported by path.
_ROOT = Path(__file__).resolve().parents[1]
_AUTH_NAME = "newapi_auth_" + hashlib.sha256(str(_ROOT).encode()).hexdigest()[:16]
if _AUTH_NAME not in sys.modules:
    _spec = importlib.util.spec_from_file_location(_AUTH_NAME, _ROOT / "newapi_auth.py")
    _module = importlib.util.module_from_spec(_spec)
    sys.modules[_AUTH_NAME] = _module
    _spec.loader.exec_module(_module)
newapi_auth = sys.modules[_AUTH_NAME]


class LatticeLoginRequest(BaseModel):
    username: str
    password: str
    portal_url: Optional[str] = None


@router.post("/auth/login")
def latticecode_login_endpoint(payload: LatticeLoginRequest) -> Dict[str, Any]:
    """Authenticate with New API using username & password, adopt the account's token, activate provider."""
    from hermes_cli.auth_constants import AuthError
    from hermes_cli.config import set_config_value

    try:
        portal_input = (payload.portal_url or "").strip() or newapi_auth._portal_url()
        portal, inference_url = newapi_auth.normalize_lattice_urls(portal_input)

        with httpx.Client(timeout=15.0) as client:
            newapi_auth.revoke_previous_lattice_session()
            api_key, user_info = newapi_auth.login_new_api(client, portal, payload.username.strip(), payload.password)
            models = user_info.get("models") or []
            default_model = user_info.get("default_model") or (models[0] if models else "")

        if not models:
            raise AuthError("该账户没有有效token，无可用模型", code="no_models")
        if "qwen3.8-27b-5090" in models:
            default_model = "qwen3.8-27b-5090"
            models = ["qwen3.8-27b-5090"] + [m for m in models if m != "qwen3.8-27b-5090"]

        state = {
            "auth_method": "password",
            "api_key": api_key,
            "username": payload.username.strip(),
            "password": payload.password,
            "portal_url": portal,
            "user_info": user_info,
            "access_token": user_info.get("access_token"),
            "session_sid": user_info.get("session_sid"),
            "cookies": user_info.get("cookies"),
            "inference_base_url": inference_url,
            "allowed_models": models,
            "default_model": default_model,
            "token_refreshed_at": time.time(),
            "logged_in": True,
        }
        newapi_auth._save_lattice_state(state, carries_inference=True)

        set_config_value("model.provider", newapi_auth.LATTICE_PROVIDER)
        if default_model:
            set_config_value("model.default", default_model)
        set_config_value("model.base_url", inference_url)
        set_config_value("free_tier.portal_url", portal)
        set_config_value("free_tier.inference_url", inference_url)

        return {
            "ok": True,
            "username": payload.username.strip(),
            "provider": newapi_auth.LATTICE_PROVIDER,
            "model": default_model,
            "models": models,
            "portal_url": portal,
            "inference_base_url": inference_url,
        }
    except Exception as exc:
        logger.warning("New API login failed for %s: %s", payload.username, exc)
        return {"ok": False, "message": str(exc)}


@router.post("/auth/logout")
def latticecode_logout_endpoint() -> Dict[str, Any]:
    """Log out from New API / LatticeCode, revoking the server session and clearing credentials."""
    cleared = newapi_auth.logout_lattice()
    return {"ok": bool(cleared), "provider": newapi_auth.LATTICE_PROVIDER}


@router.get("/auth/status")
def latticecode_status_endpoint() -> Dict[str, Any]:
    """The stored account: logged in, which user, which endpoint, which models."""
    from hermes_cli.auth import get_auth_status

    status = get_auth_status(newapi_auth.LATTICE_PROVIDER)
    state = newapi_auth.current_lattice_state() or {}
    username = str(state.get("username") or "")
    return {
        "ok": True,
        "provider": newapi_auth.LATTICE_PROVIDER,
        "logged_in": bool(status.get("logged_in")),
        "username": username,
        "portal_url": state.get("portal_url") or newapi_auth._portal_url(),
        "inference_base_url": state.get("inference_base_url") or newapi_auth._inference_url(),
        "model": state.get("default_model") or newapi_auth.get_lattice_default_model(),
        "models": sorted(newapi_auth.get_lattice_allowed_models()),
    }
