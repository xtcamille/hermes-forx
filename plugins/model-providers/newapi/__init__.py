"""New API / LatticeCode provider profile (ForX).

The ``latticecode`` provider id is kept: ForX desktop and CLI installs already carry it in
``auth.json`` (``providers.latticecode``) and ``config.yaml`` (``model.provider``). Login, token
refresh, model sync, guest identity and logout live in ``newapi_auth``; core sees the provider
only through the provider-owned auth seams of ``providers.base.ProviderProfile``.
"""
from __future__ import annotations

from typing import Any

from providers import register_provider
from providers.base import ProviderProfile

from . import newapi_auth

SOURCE = "newapi"


def _auth_handler(action: str, args: Any) -> bool:
    """Own ``hermes auth add|status|logout|refresh|disconnect latticecode``."""
    if action == "disconnect":
        return bool(newapi_auth.logout_lattice())
    return bool(newapi_auth.lattice_auth_handler(action, args))


def _model_setup_flow(config: Any, current_model: str, args: Any) -> None:
    """``hermes model`` step: sign in when needed, then keep or pick one of the account's models."""
    from hermes_cli.model_setup import persist_model_selection

    if _signed_in_row() is None and not newapi_auth._handle_lattice_login(args):
        return
    models = sorted(newapi_auth.get_lattice_allowed_models())
    if not models:
        return
    model = current_model if current_model in models else newapi_auth.get_lattice_default_model()
    persist_model_selection(model, newapi_auth.LATTICE_PROVIDER, base_url=newapi_auth._inference_url())
    print(f"Active provider set to {newapi_auth.LATTICE_PROVIDER}, model {model}.")


def _signed_in_row() -> dict[str, Any] | None:
    """The stored account (or guest) as one pool row; no network, so pool loading stays cheap."""
    state = newapi_auth.current_lattice_state()
    if not isinstance(state, dict):
        return None
    if state.get("auth_method") == "password" or state.get("logged_in"):
        token = str(state.get("api_key") or "").strip()
        account = str(state.get("username") or "")
    elif newapi_auth.is_lattice_guest_state(state):
        token = str(state.get("access_token") or "").strip()
        account = ""
    else:
        return None
    if not token:
        return None
    return {
        "source": SOURCE,
        "access_token": token,
        "base_url": str(state.get("inference_base_url") or newapi_auth._inference_url()).rstrip("/"),
        "label": f"New API ({account})" if account else "New API",
    }


class NewApiProfile(ProviderProfile):
    """New API portal: username/password login mints the inference token; sessions live in auth.json."""

    def resolve_aux_model(self, *, vision: bool = False) -> str:
        # The account's (or the guest tier's) default model, as synchronized from the portal.
        return newapi_auth.get_lattice_default_model() or ""

    def resolve_api_key_secret(self) -> tuple[str, str] | None:
        # Status pickers call this on every listing: the stored token only, no network. A rotated
        # or dead token is re-minted by refresh_runtime_credentials on the request that proves it.
        row = _signed_in_row()
        return (row["access_token"], "auth_store") if row else None

    def runtime_base_url(self, *, api_key: str, default: str, env_url: str) -> str | None:
        # The signed-in account's endpoint wins over the bundled default: a login may target
        # another New API portal, and the inference URL it synchronized is the one that serves.
        return newapi_auth._inference_url() or None

    def refresh_runtime_credentials(self, *, reason: str) -> tuple[str, str | None] | None:
        try:
            creds = newapi_auth.resolve_lattice_runtime_credentials(force_refresh=True)
        except Exception:  # AuthError and transport failures: nothing fresher to adopt
            return None
        key = str(creds.get("api_key") or "").strip()
        return (key, creds.get("base_url")) if key else None

    def is_stale_credential_error(self, *, status_code: int | None, message: str) -> bool:
        # New API reports a deleted or rotated token as an auth failure naming the token.
        text = (message or "").lower()
        return status_code in (401, 403) and any(
            marker in text for marker in ("token", "令牌", "unavailable", "不可用", "expired", "过期"))

    def seed_pool_credentials(self, *, suppressed_sources: frozenset[str],
                              explicitly_configured: bool) -> list[dict]:
        if SOURCE in suppressed_sources:
            return []
        row = _signed_in_row()
        return [row] if row else []

    def remove_credential_source(self, source: str) -> tuple[tuple[str, ...], tuple[str, ...]] | None:
        if source != SOURCE:
            return None
        newapi_auth.logout_lattice()
        return (SOURCE,), ()

    def fetch_models(self, *, api_key: str | None = None, base_url: str | None = None,
                     timeout: float = 8.0) -> list[str] | None:
        # The account's token scopes the model list (New API /api/pricing), so the signed-in
        # state is the catalog; the preferred model leads.
        models = sorted(newapi_auth.get_lattice_allowed_models())
        if not models:
            return None
        preferred = "qwen3.8-27b-5090"
        return [preferred] + [m for m in models if m != preferred] if preferred in models else models

    def missing_credentials_hint(self) -> str | None:
        return "No API key configured. 请先登录 New API 平台账号（桌面端登录，或运行 `hermes auth add latticecode`）。"


newapi = NewApiProfile(
    name="latticecode", aliases=("lattice", "lattice-code", "latticecode-free"),
    display_name="New API", description="New API / 自定义模型平台（ForX 账号登录）",
    # An api-key profile needs an env var to be mirrored into PROVIDER_REGISTRY; the login's
    # stored token resolves first (resolve_api_key_secret), the env var is the manual fallback.
    base_url=newapi_auth.DEFAULT_LATTICE_INFERENCE_URL, env_vars=("LATTICE_API_KEY",),
    base_url_env_var="LATTICE_INFERENCE_URL",
    auth_type="api_key",
    auth_handler=_auth_handler,
    model_setup_flow=_model_setup_flow,
    default_aux_model=newapi_auth.DEFAULT_LATTICE_MODEL,
    fallback_models=("qwen3.8-27b-5090", newapi_auth.DEFAULT_LATTICE_MODEL),
)

register_provider(newapi)
