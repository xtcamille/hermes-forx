"""Two HERMES_HOMEs, A -> B -> A: the New API and enterprise knowledge base logins of one profile
never leak into another, and returning to a profile finds its own session exactly as left."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import httpx
import pytest

NEWAPI = Path(__file__).resolve().parents[2] / "plugins/model-providers/newapi"
KB = Path(__file__).resolve().parents[2] / "plugins/enterprise-kb"


def _load(name, path, *, package=False):
    kwargs = {"submodule_search_locations": [str(path.parent)]} if package else {}
    spec = importlib.util.spec_from_file_location(name, path, **kwargs)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def newapi():
    return _load("newapi_isolation_under_test", NEWAPI / "__init__.py", package=True)


@pytest.fixture(scope="module")
def kb():
    return _load("kb_isolation_under_test", KB / "__init__.py", package=True)


@pytest.fixture
def fake_portal(monkeypatch):
    """The provider test's fake New API portal, extended to two accounts and a RAGFlow."""
    from tests.plugins.test_newapi_provider_plugin import FakeLatticeServer

    accounts = {"alice": "pwd-a", "bob": "pwd-b"}
    tokens = {"alice": "sk-alice-key", "bob": "sk-bob-key"}

    class TwoAccountServer(FakeLatticeServer):
        def handler(self, request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if "/api/v1/" in path and path.endswith("/login"):
                body = json.loads(request.content.decode("utf-8"))
                user = body.get("email") or body.get("username")
                return httpx.Response(200, json={"code": 0, "data": {"token": f"rag-{user}", "username": user}})
            if "/api/v1/" in path and (path.endswith("/datasets") or path.endswith("/dataset")):
                user = request.headers.get("Authorization", "").removeprefix("Bearer rag-")
                return httpx.Response(200, json={"code": 0, "data": [{"id": f"kb_of_{user}", "name": f"kb of {user}", "document_count": 1}]})
            if path.endswith("/api/user/login"):
                body = json.loads(request.content.decode("utf-8"))
                user = body.get("username")
                if accounts.get(user) != body.get("password"):
                    return httpx.Response(200, json={"success": False, "message": "Invalid password"})
                return httpx.Response(200, headers={"Set-Cookie": f"session={user}; Path=/"},
                                      json={"success": True, "data": {"access_token": f"jwt-{user}", "id": 1, "username": user, "role": 1}})
            if "/api/token/batch/keys" in path:
                user = request.headers.get("Authorization", "").removeprefix("Bearer jwt-")
                return httpx.Response(200, json={"success": True, "data": {"keys": {"1": tokens[user]}}})
            if "/api/token" in path and request.method == "GET":
                user = request.headers.get("Authorization", "").removeprefix("Bearer jwt-")
                return httpx.Response(200, json={"success": True, "data": [{"id": 1, "key": "masked", "unmasked_key": tokens[user], "status": 1}]})
            return super().handler(request)

    server = TwoAccountServer()
    server.models_endpoint_models = ["qwen3.8-27b-5090"]
    transport = httpx.MockTransport(server.handler)

    class MockHttpxClient(httpx.Client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", MockHttpxClient)
    return server


def test_two_homes_keep_their_own_logins(tmp_path, monkeypatch, newapi, kb, fake_portal):
    from hermes_cli.auth import get_auth_status, get_provider_auth_state

    home_a, home_b = tmp_path / "A", tmp_path / "B"
    for home in (home_a, home_b):
        home.mkdir()
    auth = newapi.newapi_auth
    api = _load("newapi_isolation_api", NEWAPI / "dashboard/plugin_api.py")

    def use(home):
        monkeypatch.setenv("HERMES_HOME", str(home))

    # A: alice signs in to New API and the knowledge base as alice@corp
    use(home_a)
    assert api.latticecode_login_endpoint(api.LatticeLoginRequest(username="alice", password="pwd-a"))["ok"]
    kb.auth_ragflow.login_ragflow(username="alice@corp", password="x")
    kb.auth_ragflow.set_session_active_datasets("sess-A", ["kb_of_alice@corp"])
    assert get_auth_status("latticecode")["logged_in"] is True

    # B: a different account, a different knowledge base
    use(home_b)
    assert get_auth_status("latticecode")["logged_in"] is False, "B must not see A's login"
    assert kb.auth_ragflow.get_ragflow_auth_state(auto_login=False) is None, "B must not see A's knowledge base"
    assert api.latticecode_login_endpoint(api.LatticeLoginRequest(username="bob", password="pwd-b"))["ok"]
    kb.auth_ragflow.login_ragflow(username="bob@corp", password="x")
    assert auth.current_lattice_state()["username"] == "bob"
    assert auth.resolve_lattice_runtime_credentials()["api_key"] == "sk-bob-key"
    assert kb.auth_ragflow.get_ragflow_auth_state()["username"] == "bob@corp"

    # Back to A: its own account and dataset selection, untouched by B
    use(home_a)
    assert auth.current_lattice_state()["username"] == "alice"
    assert auth.resolve_lattice_runtime_credentials()["api_key"] == "sk-alice-key"
    assert kb.auth_ragflow.get_ragflow_auth_state()["username"] == "alice@corp"
    assert kb.auth_ragflow.get_session_active_datasets("sess-A") == ["kb_of_alice@corp"]
    assert get_auth_status("latticecode")["logged_in"] is True

    # Each store on disk holds only its own account
    import json
    store_a = json.loads((home_a / "auth.json").read_text(encoding="utf-8"))
    store_b = json.loads((home_b / "auth.json").read_text(encoding="utf-8"))
    assert store_a["providers"]["latticecode"]["username"] == "alice"
    assert store_b["providers"]["latticecode"]["username"] == "bob"
    assert store_a["providers"]["enterprise_kb"]["username"] == "alice@corp"
    assert store_b["providers"]["enterprise_kb"]["username"] == "bob@corp"


def test_logout_in_one_home_leaves_the_other(tmp_path, monkeypatch, newapi, fake_portal):
    from hermes_cli.auth import get_provider_auth_state

    auth = newapi.newapi_auth
    api = _load("newapi_isolation_api_2", NEWAPI / "dashboard/plugin_api.py")
    home_a, home_b = tmp_path / "A", tmp_path / "B"
    for home in (home_a, home_b):
        home.mkdir()

    monkeypatch.setenv("HERMES_HOME", str(home_a))
    assert api.latticecode_login_endpoint(api.LatticeLoginRequest(username="alice", password="pwd-a"))["ok"]
    monkeypatch.setenv("HERMES_HOME", str(home_b))
    assert api.latticecode_login_endpoint(api.LatticeLoginRequest(username="bob", password="pwd-b"))["ok"]

    monkeypatch.setenv("HERMES_HOME", str(home_a))
    assert api.latticecode_logout_endpoint()["ok"] is True
    assert auth.current_lattice_state() is None

    monkeypatch.setenv("HERMES_HOME", str(home_b))
    assert auth.current_lattice_state()["username"] == "bob"
    assert get_provider_auth_state("latticecode")["api_key"] == "sk-bob-key"
