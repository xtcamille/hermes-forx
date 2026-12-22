"""Enterprise knowledge base (RAGFlow) for ForX: account login, per-session dataset selection,
and the ``enterprise_kb`` toolset. Ported from the fork's ``tools/enterprise_kb_tool.py``,
``tui_gateway/methods_enterprise_kb.py`` and ``web_routers/enterprise_kb.py``; the RAGFlow
client lives in ``auth_ragflow`` and the dashboard routes in ``dashboard/plugin_api.py``.
"""
from __future__ import annotations

import logging
from typing import Any

from . import auth_ragflow
from tools.registry import no_cache_check_fn, tool_error, tool_result

logger = logging.getLogger(__name__)

SEARCH_SCHEMA = {
    "name": "search_enterprise_kb",
    "description": (
        "Search the enterprise knowledge base (RAGFlow) for relevant documents, manuals, and specifications. "
        "Returns the most relevant text chunks from the authorized knowledge bases."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query or question to retrieve enterprise knowledge for.",
            },
            "dataset_ids": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Optional list of dataset IDs to search in. If omitted, uses the datasets selected for this session or all accessible datasets.",
            },
            "top_k": {
                "type": "integer",
                "description": "Maximum number of relevant chunks to retrieve (default: 6).",
                "default": 6,
            },
        },
        "required": ["query"],
    },
}

LIST_SCHEMA = {
    "name": "list_enterprise_kb",
    "description": "List all accessible enterprise knowledge bases (datasets) and their document counts for the currently logged in account.",
    "parameters": {"type": "object", "properties": {}},
}


@no_cache_check_fn
def _check_enterprise_kb() -> bool:
    """True when the enterprise knowledge base is logged in."""
    return auth_ragflow.is_ragflow_logged_in()


def _handle_search_enterprise_kb(args: dict, **kwargs) -> str:
    """Search the enterprise knowledge base in the datasets this session selected."""
    query = str(args.get("query", "")).strip()
    if not query:
        return tool_error("query is required")

    session_id = kwargs.get("session_id")
    allowed_ids = auth_ragflow.get_session_active_datasets(session_id)
    if not allowed_ids:
        return tool_result(
            success=True,
            content="No enterprise knowledge base datasets are selected or active for this conversation. "
                    "The user has not selected or enabled any knowledge base datasets. "
                    "Do not attempt to search; please answer the user's question directly using your general knowledge, "
                    "or inform the user that they can select a knowledge base from the chat controls if they want to query internal documents."
        )

    requested_ids = args.get("dataset_ids")
    if requested_ids and isinstance(requested_ids, list):
        dataset_ids = [str(x) for x in requested_ids if str(x) in allowed_ids]
        if not dataset_ids:
            return tool_result(
                success=True,
                content=f"The requested dataset ID(s) {requested_ids} are not selected or enabled for this conversation. "
                        f"Active dataset(s) for this session: {allowed_ids}. "
                        "Do not search unselected datasets. Please answer based on your general knowledge or using only the active datasets."
            )
    else:
        dataset_ids = allowed_ids

    try:
        chunks = auth_ragflow.search_ragflow(query, dataset_ids=dataset_ids, top_k=int(args.get("top_k") or 6))
    except Exception as exc:
        logger.warning("Enterprise KB search failed: %s", exc)
        return tool_error(f"Enterprise knowledge base search failed: {exc}")

    if not chunks:
        target_hint = f"in specified datasets ({len(dataset_ids)} selected)" if dataset_ids else "in enterprise knowledge base"
        return tool_result(success=True, content=f"No relevant document content found {target_hint} for query: '{query}'.")

    parts = []
    for i, c in enumerate(chunks, 1):
        score = c.get("similarity", 0.0)
        score_str = f" (similarity: {score:.2f})" if score > 0 else ""
        parts.append(f"### [{i}] 《{c.get('document_name', 'Unknown Document')}》{score_str}\n{c.get('content', '').strip()}")
    return tool_result(success=True, content="\n\n---\n\n".join(parts), chunk_count=len(chunks))


def _handle_list_enterprise_kb(args: dict, **kwargs) -> str:
    """List the account's knowledge bases and mark the ones active for this session."""
    try:
        datasets = auth_ragflow.fetch_ragflow_datasets()
    except Exception as exc:
        return tool_error(f"Failed to fetch enterprise knowledge base list: {exc}")
    if not datasets:
        return tool_result(success=True, content="No knowledge bases found for current account.", datasets=[])

    active_ids = set(auth_ragflow.get_session_active_datasets(kwargs.get("session_id")))
    lines = [f"Found {len(datasets)} accessible enterprise knowledge base(s):"]
    for d in datasets:
        tag = "[ACTIVE in this session]" if str(d.get("id")) in active_ids else "[NOT SELECTED in this session - DO NOT SEARCH]"
        lines.append(f"- **{d['name']}** (ID: `{d['id']}`, Documents: {d['document_count']}) {tag}")
        if d.get("description"):
            lines.append(f"  *Description*: {d['description']}")
    return tool_result(success=True, content="\n".join(lines), datasets=datasets)


def _display_username(username: Any) -> str:
    return "默认账户" if (not username or username == auth_ragflow.RAGFLOW_DEFAULT_USERNAME) else str(username)


def _status_payload() -> dict:
    state = auth_ragflow.get_ragflow_auth_state() or {}
    return {
        "logged_in": auth_ragflow.is_ragflow_logged_in(),
        "username": _display_username(state.get("username")),
        "raw_username": state.get("username"),
        "base_url": state.get("base_url") or auth_ragflow.RAGFLOW_DEFAULT_URL,
        "datasets": state.get("cached_datasets", []),
    }


def _rpc_status(params: dict, **kwargs) -> dict:
    return _status_payload()


def _rpc_login(params: dict, **kwargs) -> dict:
    username = params.get("username") or auth_ragflow.RAGFLOW_DEFAULT_USERNAME
    password = params.get("password") or auth_ragflow.RAGFLOW_DEFAULT_PASSWORD
    base_url = params.get("base_url") or auth_ragflow.RAGFLOW_DEFAULT_URL
    if not username or not password:
        raise ValueError("Username and password are required")
    state = auth_ragflow.login_ragflow(username=username, password=password, base_url=base_url)
    return {"success": True, "username": _display_username(state.get("username")),
            "base_url": state.get("base_url"), "datasets": state.get("cached_datasets", [])}


def _rpc_datasets(params: dict, **kwargs) -> dict:
    return {"datasets": auth_ragflow.fetch_ragflow_datasets()}


def _rpc_set_session_datasets(params: dict, **kwargs) -> dict:
    session_id = params.get("session_id") or kwargs.get("session_id") or ""
    dataset_ids = params.get("dataset_ids", [])
    auth_ragflow.set_session_active_datasets(session_id, dataset_ids)
    return {"success": True, "session_id": session_id, "dataset_ids": dataset_ids}


def _rpc_logout(params: dict, **kwargs) -> dict:
    auth_ragflow.clear_ragflow_auth_state()
    return {"success": True}


def register(ctx) -> None:
    ctx.register_tool(
        name="search_enterprise_kb", toolset="enterprise_kb", schema=SEARCH_SCHEMA,
        handler=_handle_search_enterprise_kb, check_fn=_check_enterprise_kb, requires_env=[],
        is_async=False, description="Search enterprise knowledge base (RAGFlow)", emoji="\U0001f4da",
    )
    ctx.register_tool(
        name="list_enterprise_kb", toolset="enterprise_kb", schema=LIST_SCHEMA,
        handler=_handle_list_enterprise_kb, check_fn=_check_enterprise_kb, requires_env=[],
        is_async=False, description="List accessible enterprise knowledge bases (RAGFlow)", emoji="\U0001f4da",
    )
    # Served to gateway clients as plugin.enterprise-kb.<name>.
    ctx.register_rpc("status", _rpc_status)
    ctx.register_rpc("login", _rpc_login)
    ctx.register_rpc("datasets", _rpc_datasets)
    ctx.register_rpc("set_session_datasets", _rpc_set_session_datasets)
    ctx.register_rpc("logout", _rpc_logout)
