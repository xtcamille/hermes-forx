"""Tests for the New API / LatticeCode provider plugin (ForX).

Ported from the fork's ``tests/hermes_cli/test_lattice_free_tier.py``: the plugin owns the login
through the provider-owned auth seams, the credential pool row it seeds is what ``get_auth_status``
and ``resolve_provider`` read, and the dashboard routes live in the plugin's ``dashboard/`` half.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from argparse import Namespace
from pathlib import Path
from typing import Dict

import httpx
import pytest

PLUGIN = Path(__file__).resolve().parents[2] / "plugins/model-providers/newapi"


def _load(name: str, path: Path, *, package: bool = False):
    kwargs = {"submodule_search_locations": [str(path.parent)]} if package else {}
    spec = importlib.util.spec_from_file_location(name, path, **kwargs)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def plugin():
    """The provider package, imported by path; its import registers the ``latticecode`` profile."""
    return _load("newapi_provider_under_test", PLUGIN / "__init__.py", package=True)


@pytest.fixture(scope="module")
def auth(plugin):
    return plugin.newapi_auth


@pytest.fixture(scope="module")
def api():
    return _load("newapi_provider_api_under_test", PLUGIN / "dashboard/plugin_api.py")


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "hermes_home"
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("HERMES_HOME", str(home))
    for key in ("OPENROUTER_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    return home


class FakeLatticeServer:
    def __init__(self):
        self.mint_count = 0
        self.exchange_count = 0
        self.tokens: Dict[str, str] = {}
        self.token_allowed_models = None
        self.token_default_model = None
        self.models_endpoint_models = None
        self.user_tokens: list = []
        self.logout_called = False
        self.stock_new_api = False
        self.logout_requests: list = []
        self.events: list = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/anonymous/create"):
            self.mint_count += 1
            token = f"anon_lattice_test_{self.mint_count}"
            self.tokens[token] = f"jwt_access_{self.mint_count}"
            return httpx.Response(201, json={"device_id": f"dev_{self.mint_count}", "token": token, "tier": "free"})
        if path.endswith("/anonymous/token"):
            self.exchange_count += 1
            data = json.loads(request.content.decode("utf-8"))
            token = data.get("token")
            if token in self.tokens:
                body = {
                    "access_token": self.tokens[token],
                    "expires_in": 3600,
                    "inference_base_url": "https://api.latticecode.test/v1"
                }
                if self.token_allowed_models is not None:
                    body["allowed_models"] = self.token_allowed_models
                if self.token_default_model is not None:
                    body["default_model"] = self.token_default_model
                return httpx.Response(200, json=body)
            return httpx.Response(404, json={"error": "unknown_token"})
        if path.endswith("/models"):
            models = self.models_endpoint_models or ["latticecode/free-coder", "latticecode/free-chat"]
            return httpx.Response(200, json={"object": "list", "data": [{"id": m, "object": "model"} for m in models]})
        if path.endswith("/api/user/login"):
            data = json.loads(request.content.decode("utf-8"))
            if data.get("password") == "bad_pass":
                return httpx.Response(200, json={"success": False, "message": "Invalid password"})
            if data.get("password") == "conflict_pass":
                return httpx.Response(409, json={"code": "AUTH_SESSION_LIMIT", "message": "Conflict"})
            self.events.append(("login", data.get("username")))
            return httpx.Response(200, headers={"Set-Cookie": f"session={data.get('username')}; Path=/"}, json={
                "success": True, "message": "",
                "data": {
                    "access_token": "jwt_test_access_token",
                    "id": 1,
                    "username": data.get("username", "testuser"),
                    "role": 1
                }
            })
        if "/api/user/auth/logout" in path or "/api/user/logout" in path:
            if self.stock_new_api and not (path.endswith("/api/user/logout") and request.method == "GET"):
                return httpx.Response(404)
            self.logout_requests.append(request)
            self.events.append(("logout", request.headers.get("Cookie"), request.headers.get("X-Auth-Session")))
            self.logout_called = True
            return httpx.Response(200, json={"success": True, "data": {"cookie_cleared": True}})
        if "/api/pricing" in path:
            return httpx.Response(200, json={
                "success": True,
                "data": [{"model_name": "deepseek-v4.1-flash"}, {"model_name": "qwen3.8-flash"}]
            })
        if "/api/token/batch/keys" in path:
            auth_header = request.headers.get("Authorization")
            if not auth_header or "Bearer jwt_test_access_token" not in auth_header:
                return httpx.Response(401, json={"success": False, "message": "Unauthorized, invalid access token"})
            data = json.loads(request.content.decode("utf-8"))
            ids = data.get("ids") or []
            keys = {}
            for t in self.user_tokens:
                if t.get("id") in ids:
                    keys[str(t["id"])] = t.get("unmasked_key") or t.get("key")
            return httpx.Response(200, json={"success": True, "data": {"keys": keys}})
        if "/api/token" in path:
            auth_header = request.headers.get("Authorization")
            if not auth_header or "Bearer jwt_test_access_token" not in auth_header:
                return httpx.Response(401, json={"success": False, "message": "Unauthorized, invalid access token"})
            if request.method == "GET":
                return httpx.Response(200, json={"success": True, "data": self.user_tokens})
            if request.method == "POST":
                new_key = f"sk-created-test-{len(self.user_tokens) + 1}"
                token_entry = {"id": len(self.user_tokens) + 1, "name": "Hermes Agent", "key": new_key, "status": 1}
                self.user_tokens.append(token_entry)
                return httpx.Response(200, json={"success": True, "data": token_entry})
        return httpx.Response(404)


@pytest.fixture
def fake_lattice(monkeypatch):
    """Every httpx.Client the plugin (either module instance) opens talks to the fake portal."""
    server = FakeLatticeServer()
    transport = httpx.MockTransport(server.handler)

    class MockHttpxClient(httpx.Client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", MockHttpxClient)
    return server


class TestProviderRegistration:
    def test_profile_is_registered_with_its_alias(self, plugin):
        from providers import get_provider_profile

        # The bundled-plugin discovery registers the package a second time (last registration wins),
        # so compare the registration, not the module instance.
        assert type(get_provider_profile("latticecode")).__name__ == "NewApiProfile"
        assert get_provider_profile("latticecode").name == "latticecode"
        assert get_provider_profile("lattice").name == "latticecode"

    def test_profile_attributes(self, plugin):
        profile = plugin.newapi
        assert profile.display_name == "New API"
        assert profile.auth_type == "api_key"
        assert "qwen3.8-27b-5090" in profile.fallback_models
        assert "latticecode/free-coder" in profile.fallback_models
        assert profile.default_aux_model == "latticecode/free-coder"
        assert profile.auth_handler is plugin._auth_handler
        assert profile.model_setup_flow is plugin._model_setup_flow

    def test_mirrored_into_auth_registry(self, plugin):
        from hermes_cli.auth import PROVIDER_REGISTRY, get_auth_status

        assert "latticecode" in PROVIDER_REGISTRY
        assert PROVIDER_REGISTRY["latticecode"].auth_type == "api_key"
        status = get_auth_status("latticecode")
        assert status["logged_in"] is False


class TestIdentityLifecycle:
    def test_fresh_install_mints_and_persists_identity(self, fake_lattice, home, auth):
        from hermes_cli.auth import _load_auth_store

        state = auth.ensure_lattice_identity(explicit=True, carries_inference=True)
        assert state is not None
        assert state["auth_method"] == "anonymous"
        assert state["anon_token"].startswith("anon_lattice_test_")
        assert state["access_token"].startswith("jwt_access_")
        assert fake_lattice.mint_count == 1
        assert fake_lattice.exchange_count == 1

        # Second call does not hit network
        state2 = auth.ensure_lattice_identity(explicit=True)
        assert state2["anon_token"] == state["anon_token"]
        assert fake_lattice.mint_count == 1

        store = _load_auth_store()
        assert store["active_provider"] == "latticecode"
        assert "latticecode" in store["providers"]

    def test_runtime_credentials_return_valid_tokens(self, fake_lattice, home, auth):
        creds = auth.resolve_lattice_runtime_credentials()
        assert creds["api_key"].startswith("jwt_access_")
        assert "https://" in creds["base_url"]


class TestPriorityResolution:
    def test_blank_install_resolves_to_latticecode(self, fake_lattice, home, auth):
        from hermes_cli.auth import get_auth_status, resolve_provider

        auth.ensure_lattice_identity(explicit=True, carries_inference=True)

        # The guest row the profile seeds is what the active-provider rung reads.
        assert get_auth_status("latticecode")["logged_in"] is True
        assert resolve_provider("auto") == "latticecode"

    def test_user_api_key_preempts_free_tier(self, fake_lattice, home, auth, monkeypatch):
        from hermes_cli.auth import resolve_provider

        auth.ensure_lattice_identity(explicit=True, carries_inference=True)
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-testkey")
        assert resolve_provider("auto") == "anthropic"

    def test_explicit_provider_always_wins(self, fake_lattice, home, auth, monkeypatch):
        from hermes_cli.auth import resolve_provider

        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-testkey")
        auth.ensure_lattice_identity(explicit=True, carries_inference=True)
        assert resolve_provider("latticecode") == "latticecode"


class TestMultiModelWhitelistAndPinning:
    def test_allowed_free_models_are_preserved(self, auth):
        endpoint = "https://api.latticecode.com/v1"
        assert auth.pin_lattice_model(endpoint, "latticecode/free-coder") == "latticecode/free-coder"
        assert auth.pin_lattice_model(endpoint, "latticecode/free-chat") == "latticecode/free-chat"
        assert auth.pin_lattice_model(endpoint, "latticecode/free-r1") == "latticecode/free-r1"

    def test_unauthorized_external_model_is_corrected(self, auth):
        endpoint = "https://api.latticecode.com/v1"
        assert auth.pin_lattice_model(endpoint, "gpt-4o") == "latticecode/free-coder"
        assert auth.pin_lattice_model(endpoint, "claude-3-5-sonnet") == "latticecode/free-coder"

    def test_profile_lists_the_free_models(self, auth, plugin):
        models = plugin.newapi.fetch_models()
        assert {"latticecode/free-coder", "latticecode/free-chat", "latticecode/free-r1"} <= set(models)

    def test_dynamic_models_via_token_exchange(self, fake_lattice, home, auth, plugin):
        fake_lattice.token_allowed_models = ["latticecode/special-coder", "latticecode/special-chat"]
        fake_lattice.token_default_model = "latticecode/special-coder"

        state = auth.ensure_lattice_identity(explicit=True, carries_inference=True)
        assert state is not None
        assert state["allowed_models"] == ["latticecode/special-coder", "latticecode/special-chat"]

        active_models = auth.get_lattice_allowed_models()
        assert "latticecode/special-coder" in active_models
        assert "latticecode/special-chat" in active_models
        assert "latticecode/free-r1" not in active_models

        endpoint = "https://api.latticecode.com/v1"
        assert auth.pin_lattice_model(endpoint, "latticecode/special-coder") == "latticecode/special-coder"
        assert auth.pin_lattice_model(endpoint, "latticecode/free-r1") == "latticecode/special-coder"

        assert plugin.newapi.fetch_models() == ["latticecode/special-chat", "latticecode/special-coder"]

    def test_dynamic_models_via_v1_models_endpoint(self, fake_lattice, home, auth, plugin):
        auth.ensure_lattice_identity(explicit=True, carries_inference=True)
        fake_lattice.models_endpoint_models = ["latticecode/v2-deep-think", "latticecode/v2-fast"]

        assert auth.sync_lattice_models_from_server() == ["latticecode/v2-deep-think", "latticecode/v2-fast"]
        assert auth.get_lattice_allowed_models() == frozenset({"latticecode/v2-deep-think", "latticecode/v2-fast"})
        assert plugin.newapi.fetch_models() == ["latticecode/v2-deep-think", "latticecode/v2-fast"]


class TestErrorClassificationAndAuxiliary:
    def test_is_anonymous_request(self, fake_lattice, home, auth):
        state = auth.ensure_lattice_identity(explicit=True)
        jwt = state["access_token"]
        assert auth.is_lattice_anonymous_request("latticecode", jwt) is True
        assert auth.is_lattice_anonymous_request("latticecode", "sk-random-real-key") is False
        assert auth.is_lattice_anonymous_request("openrouter", jwt) is False

    def test_auxiliary_client_resolves(self, fake_lattice, home, auth, plugin):
        auth.ensure_lattice_identity(explicit=True)
        assert plugin.newapi.resolve_aux_model() == "latticecode/free-coder"
        from agent.auxiliary_client import resolve_provider_client

        client, model = resolve_provider_client("latticecode")
        assert client is not None
        assert model == "latticecode/free-coder"


class TestAccountAuth:
    def test_login_fetches_existing_new_api_token(self, fake_lattice, home, auth, monkeypatch):
        from hermes_cli.auth import get_auth_status

        fake_lattice.user_tokens = [{"id": 1, "name": "Default", "key": "sk-existing-new-api-key", "status": 1}]
        monkeypatch.setattr("builtins.input", lambda prompt: "test_dev@example.com")
        monkeypatch.setattr("getpass.getpass", lambda prompt: "secret123")

        assert auth.lattice_auth_handler("login", Namespace()) is True

        state = auth.current_lattice_state()
        assert state is not None
        assert state["auth_method"] == "password"
        assert state["api_key"] == "sk-existing-new-api-key"
        assert state["username"] == "test_dev@example.com"

        status = get_auth_status("latticecode")
        assert status["logged_in"] is True
        assert status["key_source"] == "auth_store"

        creds = auth.resolve_lattice_runtime_credentials()
        assert creds["api_key"] == "sk-existing-new-api-key"
        assert auth.is_lattice_anonymous_request("latticecode", "sk-existing-new-api-key") is False

    def test_login_fails_when_no_token_exists(self, fake_lattice, home, auth, monkeypatch):
        fake_lattice.user_tokens = []
        monkeypatch.setattr("builtins.input", lambda prompt: "fresh_user")
        monkeypatch.setattr("getpass.getpass", lambda prompt: "pass123")

        assert auth.lattice_auth_handler("add", Namespace()) is False

        state = auth.current_lattice_state()
        assert not state or state.get("auth_method") != "password"
        assert len(fake_lattice.user_tokens) == 0

    def test_login_fails_with_invalid_credentials(self, fake_lattice, home, auth):
        from hermes_cli.auth_constants import AuthError

        with httpx.Client() as client:
            with pytest.raises(AuthError) as exc_info:
                auth.login_new_api(client, "https://api.latticecode.test", "user", "bad_pass")
            assert "Invalid password" in str(exc_info.value)

    def test_logout_reverts_to_anonymous_free_tier(self, fake_lattice, home, auth, monkeypatch):
        from hermes_cli.auth import get_auth_status

        guest_state = auth.ensure_lattice_identity(explicit=True, carries_inference=True)
        anon_token = guest_state["anon_token"]

        fake_lattice.user_tokens = [{"id": 1, "key": "sk-my-account-key", "status": 1}]
        monkeypatch.setattr("builtins.input", lambda prompt: "alice")
        monkeypatch.setattr("getpass.getpass", lambda prompt: "pwd")
        auth.lattice_auth_handler("login", Namespace())
        assert get_auth_status("latticecode")["logged_in"] is True

        auth.lattice_auth_handler("logout", Namespace())

        state = auth.current_lattice_state()
        assert state["auth_method"] == "anonymous"
        assert state["anon_token"] == anon_token
        # A guest row still carries a token; the account itself is gone.
        assert state.get("username") is None

    def test_login_rejects_api_key(self, fake_lattice, home, auth, capsys):
        assert auth.lattice_auth_handler("login", Namespace(api_key="sk-test-key")) is False
        assert "不支持 API Key 登录" in capsys.readouterr().out

    def test_normalize_lattice_urls(self, auth):
        assert auth.normalize_lattice_urls("192.168.1.100:4000") == (
            "http://192.168.1.100:4000", "http://192.168.1.100:4000/v1")
        assert auth.normalize_lattice_urls("http://192.168.1.100:4000/") == (
            "http://192.168.1.100:4000", "http://192.168.1.100:4000/v1")
        assert auth.normalize_lattice_urls("http://192.168.1.100:4000/v1") == (
            "http://192.168.1.100:4000", "http://192.168.1.100:4000/v1")
        assert auth.normalize_lattice_urls("https://custom.api.test:8000/v1/") == (
            "https://custom.api.test:8000", "https://custom.api.test:8000/v1")

    def test_logout_revokes_cookie_only_session_on_stock_new_api(self, fake_lattice, home, auth):
        """Stock New API logs in with a session cookie (no access_token) and only serves
        GET /api/user/logout; logout must still reach the server with that session."""
        fake_lattice.stock_new_api = True

        auth._save_lattice_state({
            "auth_method": "password", "logged_in": True, "api_key": "sk-stock-key", "username": "alice",
            "portal_url": "https://stock.newapi.test", "user_info": {"id": 7, "username": "alice"},
            "cookies": "session=stock-cookie",
        })

        auth.logout_lattice()

        assert len(fake_lattice.logout_requests) == 1
        req = fake_lattice.logout_requests[0]
        assert req.method == "GET"
        assert req.url.host == "stock.newapi.test"
        assert req.headers.get("Cookie") == "session=stock-cookie"
        assert req.headers.get("New-Api-User") == "7"
        assert auth.current_lattice_state() is None

    def test_refresh_relogin_revokes_previous_session_first(self, fake_lattice, home, auth):
        """A refresh that has to re-login must end the old server session before opening a new one."""
        fake_lattice.user_tokens = [{"id": 1, "key": "sk-refresh-key", "status": 1}]
        fake_lattice.models_endpoint_models = ["model-a"]

        auth._save_lattice_state({
            "auth_method": "password", "logged_in": True, "api_key": "sk-refresh-key", "username": "alice",
            "password": "pwd", "portal_url": "https://api.latticecode.test",
            "inference_base_url": "https://api.latticecode.test/v1", "access_token": "expired-token",
            "session_sid": "old-sid", "cookies": "session=old", "user_info": {"id": 1},
        })

        state = auth.refresh_lattice_token(force=True)

        assert fake_lattice.events[0] == ("logout", "session=old", "old-sid")
        assert fake_lattice.events[1] == ("login", "alice")
        assert state["access_token"] == "jwt_test_access_token"
        assert state["cookies"] == "session=alice"
        assert auth.current_lattice_state()["cookies"] == "session=alice"


class TestDashboardRoutes:
    def _login(self, api, username="alice", password="pwd", portal="https://api.latticecode.test"):
        return api.latticecode_login_endpoint(api.LatticeLoginRequest(username=username, password=password, portal_url=portal))

    def test_login_endpoint_success_and_failure(self, fake_lattice, home, api):
        fake_lattice.user_tokens = [{"id": 1, "key": "sk-endpoint-key", "status": 1}]
        res = self._login(api)
        assert res["ok"] is True and res["username"] == "alice" and res["provider"] == "latticecode"

        bad = self._login(api, password="bad_pass")
        assert bad["ok"] is False and "Invalid password" in bad["message"]

        conflict = self._login(api, password="conflict_pass")
        assert conflict["ok"] is False and "409 Conflict" in conflict["message"] and "会话冲突" in conflict["message"]

    def test_login_fails_when_no_token(self, fake_lattice, home, api):
        fake_lattice.user_tokens = []
        res = self._login(api)
        assert res["ok"] is False and "该账户没有有效token，无可用模型" in res["message"]
        assert len(fake_lattice.user_tokens) == 0  # Does NOT create a token!

    def test_login_fails_when_all_tokens_disabled(self, fake_lattice, home, api):
        fake_lattice.user_tokens = [{"id": 1, "key": "sk-disabled", "status": 0}]
        res = self._login(api)
        assert res["ok"] is False
        assert "当前token不可用，无可用模型，检查new api账户是否创建了有效token" in res["message"]
        assert len(fake_lattice.user_tokens) == 1

    def test_login_prioritizes_qwen3_8_27b_5090(self, fake_lattice, home, api):
        fake_lattice.user_tokens = [{"id": 1, "key": "sk-good-key", "status": 1}]
        fake_lattice.models_endpoint_models = ["deepseek-chat", "qwen3.8-27b-5090", "gpt-4o"]
        res = self._login(api)
        assert res["ok"] is True
        assert res["model"] == "qwen3.8-27b-5090"
        assert res["models"][0] == "qwen3.8-27b-5090"
        assert set(res["models"]) == {"qwen3.8-27b-5090", "deepseek-chat", "gpt-4o"}

    def test_login_unmasks_masked_token(self, fake_lattice, home, api, auth):
        fake_lattice.user_tokens = [{
            "id": 10, "key": "J6ph**********FYYm",
            "unmasked_key": "sk-J6phuuS0Mu7Cx5OGxmVH1Xpd0daP6biLF2JMaUoQU1NTFYYm", "status": 1,
        }]
        assert self._login(api)["ok"] is True
        state = auth.current_lattice_state()
        assert state["api_key"] == "sk-J6phuuS0Mu7Cx5OGxmVH1Xpd0daP6biLF2JMaUoQU1NTFYYm"
        assert "*" not in state["api_key"]

    def test_refresh_switches_to_next_valid_token(self, fake_lattice, home, api, auth):
        fake_lattice.user_tokens = [{"id": 1, "key": "sk-token-1", "status": 1}, {"id": 2, "key": "sk-token-2", "status": 1}]
        fake_lattice.models_endpoint_models = ["model-a", "qwen3.8-27b-5090"]
        assert self._login(api)["ok"] is True
        assert auth.current_lattice_state()["api_key"] == "sk-token-1"
        assert auth.current_lattice_state()["default_model"] == "qwen3.8-27b-5090"

        fake_lattice.user_tokens[0]["status"] = 0
        assert auth.refresh_lattice_token(force=True)["api_key"] == "sk-token-2"
        assert auth.resolve_lattice_runtime_credentials(force_refresh=True)["api_key"] == "sk-token-2"

    def test_refresh_fails_when_all_revoked(self, fake_lattice, home, api, auth):
        from hermes_cli.auth_constants import AuthError

        fake_lattice.user_tokens = [{"id": 1, "key": "sk-token-1", "status": 1}]
        fake_lattice.models_endpoint_models = ["model-a"]
        assert self._login(api)["ok"] is True
        fake_lattice.user_tokens[0]["status"] = 0
        with pytest.raises(AuthError) as exc_info:
            auth.refresh_lattice_token(force=True)
        assert "当前token不可用，无可用模型，检查new api账户是否创建了有效token" in str(exc_info.value)

    def test_login_persists_custom_portal_and_inference_urls(self, fake_lattice, home, api, auth):
        from hermes_cli.config import load_config_readonly

        fake_lattice.user_tokens = [{"id": 1, "key": "sk-endpoint-key", "status": 1}]
        res = self._login(api, portal="https://api.latticecode.test:9000")
        assert res["ok"] is True
        assert res["portal_url"] == "https://api.latticecode.test:9000"
        assert res["inference_base_url"] == "https://api.latticecode.test:9000/v1"

        state = auth.current_lattice_state()
        assert state["portal_url"] == "https://api.latticecode.test:9000"
        assert state["inference_base_url"] == "https://api.latticecode.test:9000/v1"

        cfg = load_config_readonly()
        assert cfg["model"]["base_url"] == "https://api.latticecode.test:9000/v1"
        assert cfg["free_tier"]["portal_url"] == "https://api.latticecode.test:9000"
        assert cfg["free_tier"]["inference_url"] == "https://api.latticecode.test:9000/v1"
        assert auth._portal_url() == "https://api.latticecode.test:9000"
        assert auth._inference_url() == "https://api.latticecode.test:9000/v1"
        assert auth.resolve_lattice_runtime_credentials()["base_url"] == "https://api.latticecode.test:9000/v1"

        assert api.latticecode_logout_endpoint()["ok"] is True
        assert fake_lattice.logout_called is True
        cleared = load_config_readonly()
        assert cleared.get("model", {}).get("base_url", "") == ""
        assert cleared.get("free_tier", {}).get("portal_url", "") == ""

    def test_status_endpoint_reports_the_account(self, fake_lattice, home, api):
        fake_lattice.user_tokens = [{"id": 1, "key": "sk-endpoint-key", "status": 1}]
        fake_lattice.models_endpoint_models = ["account-model-a", "qwen3.8-27b-5090"]
        before = api.latticecode_status_endpoint()
        assert before["ok"] is True and before["logged_in"] is False and before["username"] == ""
        assert self._login(api)["ok"] is True
        after = api.latticecode_status_endpoint()
        assert after["logged_in"] is True and after["username"] == "alice"
        assert "account-model-a" in after["models"] and after["model"] == "qwen3.8-27b-5090"

    def test_login_as_another_account_revokes_previous_account_session(self, fake_lattice, home, api, auth):
        fake_lattice.user_tokens = [{"id": 1, "key": "sk-endpoint-key", "status": 1}]
        assert self._login(api, username="alice")["ok"]
        fake_lattice.events.clear()
        assert self._login(api, username="bob")["ok"]
        assert fake_lattice.events[0][:2] == ("logout", "session=alice")
        assert fake_lattice.events[1] == ("login", "bob")
        assert auth.current_lattice_state()["username"] == "bob"

    def test_missing_credentials_hint_matches_desktop_setup_error_pattern(self, plugin):
        import re

        hint = plugin.newapi.missing_credentials_hint() or ""
        assert re.search(
            r"No (?:inference|Hermes|LLM) provider(?: is)? configured|no_provider_configured|set an API key|no API key|is set in config\.yaml but no (?:API key|credentials)",
            hint,
            re.IGNORECASE,
        ), hint
