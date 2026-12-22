"""Dashboard routes for the enterprise knowledge base plugin.

Mounted under ``/api/plugins/enterprise-kb/`` in the owning profile's scope. Ported from the
fork's ``hermes_cli.web_routers.enterprise_kb``.
"""
from __future__ import annotations

import hashlib
import importlib.util
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
router = APIRouter(tags=["enterprise-kb"])

_ROOT = Path(__file__).resolve().parents[1]
_AUTH_NAME = "enterprise_kb_auth_" + hashlib.sha256(str(_ROOT).encode()).hexdigest()[:16]
if _AUTH_NAME not in sys.modules:
    _spec = importlib.util.spec_from_file_location(_AUTH_NAME, _ROOT / "auth_ragflow.py")
    _module = importlib.util.module_from_spec(_spec)
    sys.modules[_AUTH_NAME] = _module
    _spec.loader.exec_module(_module)
ragflow = sys.modules[_AUTH_NAME]


class LoginRequest(BaseModel):
    username: str = Field(default=ragflow.RAGFLOW_DEFAULT_USERNAME, description="Knowledge base username or email")
    password: str = Field(default=ragflow.RAGFLOW_DEFAULT_PASSWORD, description="Knowledge base password")
    base_url: str = Field(default=ragflow.RAGFLOW_DEFAULT_URL, description="RAGFlow service URL")


class SessionDatasetsRequest(BaseModel):
    session_id: str = Field(..., description="Hermes session ID")
    dataset_ids: List[str] = Field(default_factory=list, description="Selected dataset IDs")


def _display(username: Any) -> str:
    return "默认账户" if (not username or username == ragflow.RAGFLOW_DEFAULT_USERNAME) else username


@router.post("/login")
def api_enterprise_kb_login(req: LoginRequest):
    """Log in to the enterprise knowledge base (RAGFlow)."""
    try:
        state = ragflow.login_ragflow(username=req.username, password=req.password, base_url=req.base_url)
        return {
            "success": True, "username": _display(state.get("username")), "raw_username": state.get("username"),
            "is_default": state.get("username") in (None, ragflow.RAGFLOW_DEFAULT_USERNAME),
            "base_url": state.get("base_url"), "datasets": state.get("cached_datasets", []),
        }
    except Exception as exc:
        logger.warning("Enterprise KB login API failed: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/status")
def api_enterprise_kb_status():
    """Check enterprise knowledge base authentication status."""
    state = ragflow.get_ragflow_auth_state() or {}
    username = state.get("username")
    return {
        "logged_in": ragflow.is_ragflow_logged_in(),
        "username": _display(username), "raw_username": username,
        "is_default": not username or username == ragflow.RAGFLOW_DEFAULT_USERNAME,
        "base_url": state.get("base_url") or ragflow.RAGFLOW_DEFAULT_URL,
        "datasets": state.get("cached_datasets", []),
        "logged_in_at": state.get("logged_in_at"),
    }


@router.get("/datasets")
def api_enterprise_kb_datasets():
    """Fetch the latest datasets from RAGFlow."""
    if not ragflow.is_ragflow_logged_in():
        raise HTTPException(status_code=401, detail="Enterprise knowledge base is not logged in.")
    try:
        return {"datasets": ragflow.fetch_ragflow_datasets()}
    except Exception as exc:
        logger.warning("Enterprise KB dataset fetch API failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/logout")
def api_enterprise_kb_logout():
    """Log out from the enterprise knowledge base."""
    ragflow.clear_ragflow_auth_state()
    return {"success": True}


@router.post("/reset-default")
def api_enterprise_kb_reset_default():
    """Reset the enterprise knowledge base to the default official account."""
    try:
        state = ragflow.login_ragflow(
            username=ragflow.RAGFLOW_DEFAULT_USERNAME, password=ragflow.RAGFLOW_DEFAULT_PASSWORD,
            base_url=ragflow.RAGFLOW_DEFAULT_URL,
        )
        return {
            "success": True, "username": "默认账户", "raw_username": ragflow.RAGFLOW_DEFAULT_USERNAME,
            "is_default": True, "base_url": state.get("base_url"), "datasets": state.get("cached_datasets", []),
        }
    except Exception as exc:
        logger.warning("Enterprise KB reset-default API failed: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/session-datasets")
def api_set_session_datasets(req: SessionDatasetsRequest):
    """Set the active knowledge bases for a conversation session."""
    ragflow.set_session_active_datasets(req.session_id, req.dataset_ids)
    return {"success": True, "session_id": req.session_id, "dataset_ids": req.dataset_ids}


@router.get("/session-datasets")
def api_get_session_datasets(session_id: str = Query(..., description="Hermes session ID")):
    """Get the active knowledge bases for a conversation session."""
    return {"session_id": session_id, "dataset_ids": ragflow.get_session_active_datasets(session_id)}
