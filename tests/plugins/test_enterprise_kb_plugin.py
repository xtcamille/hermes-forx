"""Tests for the enterprise knowledge base plugin (ForX): RAGFlow client, tools, RPC and routes.

Ported from the fork's ``tests/hermes_cli/test_auth_ragflow.py`` and ``tests/tools/test_enterprise_kb_tool.py``.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import httpx
import pytest

PLUGIN = Path(__file__).resolve().parents[2] / "plugins/enterprise-kb"


def _load(name: str, path: Path, *, package: bool = False):
    kwargs = {"submodule_search_locations": [str(path.parent)]} if package else {}
    spec = importlib.util.spec_from_file_location(name, path, **kwargs)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def plugin():
    return _load("enterprise_kb_under_test", PLUGIN / "__init__.py", package=True)


@pytest.fixture(scope="module")
def api():
    return _load("enterprise_kb_api_under_test", PLUGIN / "dashboard/plugin_api.py")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    return tmp_path


class FakeRagflowServer:
    def __init__(self):
        self.login_count = 0
        self.dataset_count = 0
        self.retrieval_count = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/auth/login") or path.endswith("/user/login") or path.endswith("/login"):
            self.login_count += 1
            body = json.loads(request.content.decode("utf-8")) if request.content else {}
            email = body.get("email") or body.get("username") or ""
            pwd = body.get("password") or ""
            if "nonexistent" in email or "wrong" in pwd:
                return httpx.Response(401, json={"code": 1001, "message": "Invalid password"})
            return httpx.Response(200, json={"code": 0, "data": {"token": "test_token_ragflow_xyz", "username": email}})

        if path.endswith("/datasets") or path.endswith("/dataset"):
            self.dataset_count += 1
            if "test_token" in request.headers.get("Authorization", ""):
                return httpx.Response(200, json={"code": 0, "data": [
                    {"id": "kb_test_1", "name": "技术规范库", "document_count": 15, "description": "内部技术标准"},
                    {"id": "kb_test_2", "name": "公司制度与报销", "document_count": 8, "description": "人事与财务规范"},
                ]})
            return httpx.Response(401, json={"code": 1002, "message": "Unauthorized"})

        if path.endswith("/retrieval") or path.endswith("/datasets/search"):
            self.retrieval_count += 1
            body = json.loads(request.content.decode("utf-8")) if request.content else {}
            question = body.get("question", "")
            dataset_ids = body.get("dataset_ids", [])
            return httpx.Response(200, json={"code": 0, "data": {"chunks": [{
                "content": f"关于 {question} 的报销政策详见本节。", "document_name": "财务报销规范2026.pdf",
                "dataset_id": dataset_ids[0] if dataset_ids else "kb_test_2", "similarity": 0.88,
            }]}})

        return httpx.Response(404, json={"message": "Not Found"})


@pytest.fixture
def fake_ragflow(monkeypatch):
    server = FakeRagflowServer()
    transport = httpx.MockTransport(server.handler)

    class MockHttpxClient(httpx.Client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", MockHttpxClient)
    return server


class TestRagflowClient:
    def test_normalize_ragflow_url(self, plugin):
        ragflow = plugin.auth_ragflow
        assert ragflow.normalize_ragflow_url("http://172.22.0.87/login") == "http://172.22.0.87"
        assert ragflow.normalize_ragflow_url("http://172.22.0.87/") == "http://172.22.0.87"
        assert ragflow.normalize_ragflow_url("172.22.0.87") == "http://172.22.0.87"
        assert ragflow.normalize_ragflow_url("https://rag.company.com/login/") == "https://rag.company.com"

    def test_encrypt_ragflow_password(self, plugin):
        enc = plugin.auth_ragflow.encrypt_ragflow_password("my_secret_pass")
        assert enc != "my_secret_pass"
        assert len(enc) > 100

    def test_login_datasets_retrieval_session_binding_and_logout(self, plugin, home, fake_ragflow):
        ragflow = plugin.auth_ragflow
        client = httpx.Client(transport=httpx.MockTransport(fake_ragflow.handler))

        with pytest.raises(Exception) as exc_info:
            ragflow.login_ragflow(username="nonexistent@company.com", password="wrong_password",
                                  base_url="http://172.22.0.87", client=client)
        assert "Invalid password" in str(exc_info.value) or "failed" in str(exc_info.value).lower()

        state = ragflow.login_ragflow(username="test@company.com", password="correct_pass",
                                      base_url="http://172.22.0.87", client=client)
        assert state["access_token"] == "test_token_ragflow_xyz"
        assert state["username"] == "test@company.com"
        assert len(state["cached_datasets"]) == 2
        assert ragflow.is_ragflow_logged_in() is True

        datasets = ragflow.fetch_ragflow_datasets(base_url="http://172.22.0.87", token="test_token_ragflow_xyz", client=client)
        assert [d["name"] for d in datasets] == ["技术规范库", "公司制度与报销"]

        chunks = ragflow.search_ragflow(query="差旅发票", dataset_ids=["kb_test_2"], base_url="http://172.22.0.87",
                                        token="test_token_ragflow_xyz", client=client)
        assert len(chunks) == 1
        assert chunks[0]["document_name"] == "财务报销规范2026.pdf"
        assert "差旅发票" in chunks[0]["content"]

        ragflow.set_session_active_datasets("session_123", ["kb_test_1"])
        assert ragflow.get_session_active_datasets("session_123") == ["kb_test_1"]

        ragflow.clear_ragflow_auth_state()
        assert ragflow.is_ragflow_logged_in() is False


class TestTools:
    def test_check_enterprise_kb(self, plugin, monkeypatch):
        monkeypatch.setattr(plugin.auth_ragflow, "is_ragflow_logged_in", lambda: False)
        assert plugin._check_enterprise_kb() is False
        monkeypatch.setattr(plugin.auth_ragflow, "is_ragflow_logged_in", lambda: True)
        assert plugin._check_enterprise_kb() is True

    def test_search_requires_query(self, plugin):
        assert "query is required" in json.loads(plugin._handle_search_enterprise_kb({})).get("error", "")

    def test_search_success(self, plugin, monkeypatch):
        monkeypatch.setattr(plugin.auth_ragflow, "get_session_active_datasets", lambda sid: ["kb_1"])
        monkeypatch.setattr(plugin.auth_ragflow, "search_ragflow", lambda *a, **k: [{
            "content": "员工年假为每年 10 天。", "document_name": "考勤与休假管理办法.docx", "similarity": 0.92,
        }])
        res = json.loads(plugin._handle_search_enterprise_kb({"query": "年假几天", "dataset_ids": ["kb_1"]}))
        assert res["success"] is True and res["chunk_count"] == 1
        assert "考勤与休假管理办法" in res["content"] and "每年 10 天" in res["content"]

    def test_list_datasets(self, plugin, monkeypatch):
        monkeypatch.setattr(plugin.auth_ragflow, "fetch_ragflow_datasets", lambda *a, **k: [
            {"id": "kb_1", "name": "研发代码规范", "document_count": 20, "description": "开发标准"},
            {"id": "kb_2", "name": "人事行政制度", "document_count": 5, "description": "行政制度"},
        ])
        res = json.loads(plugin._handle_list_enterprise_kb({}))
        assert res["success"] is True and len(res["datasets"]) == 2
        assert "研发代码规范" in res["content"] and "人事行政制度" in res["content"]

    def test_search_does_not_run_without_selected_datasets(self, plugin, monkeypatch):
        calls = []
        monkeypatch.setattr(plugin.auth_ragflow, "get_session_active_datasets", lambda sid: [])
        monkeypatch.setattr(plugin.auth_ragflow, "search_ragflow", lambda *a, **k: calls.append(1) or [])
        res = json.loads(plugin._handle_search_enterprise_kb({"query": "区块链"}, session_id="test_session"))
        assert res["success"] is True
        assert "No enterprise knowledge base datasets are selected" in res["content"]
        assert calls == []

    def test_search_refuses_unselected_dataset(self, plugin, monkeypatch):
        calls = []
        monkeypatch.setattr(plugin.auth_ragflow, "get_session_active_datasets", lambda sid: ["kb_2"])
        monkeypatch.setattr(plugin.auth_ragflow, "search_ragflow", lambda *a, **k: calls.append(1) or [])
        res = json.loads(plugin._handle_search_enterprise_kb({"query": "区块链架构", "dataset_ids": ["kb_1"]}, session_id="test_session"))
        assert res["success"] is True and "not selected or enabled" in res["content"]
        assert calls == []


class TestRegistration:
    def test_plugin_registers_tools_and_rpc(self, home):
        from hermes_cli.plugins import discover_plugins, get_plugin_manager
        from tools.registry import registry

        (home / "config.yaml").write_text("plugins:\n  enabled: [enterprise-kb]\n", encoding="utf-8")
        discover_plugins()
        manager = get_plugin_manager()
        row = next(r for r in manager.list_plugins() if r["key"] == "enterprise-kb")
        assert row["enabled"], row["error"]
        assert {"search_enterprise_kb", "list_enterprise_kb"} <= set(registry.get_tool_names_for_toolset("enterprise_kb"))
        methods = set(manager._plugin_rpc_methods)
        assert {"plugin.enterprise-kb.status", "plugin.enterprise-kb.login", "plugin.enterprise-kb.logout"} <= methods


class TestRpcAndRoutes:
    def test_rpc_status_login_and_logout(self, plugin, home, fake_ragflow):
        # A fresh profile holds no account yet; the first status auto-logs in with the default official account.
        assert plugin.auth_ragflow.get_ragflow_auth_state(auto_login=False) is None
        first = plugin._rpc_status({})
        assert first["logged_in"] is True and first["username"] == "默认账户"

        res = plugin._rpc_login({"username": "test@company.com", "password": "correct_pass", "base_url": "http://172.22.0.87"})
        assert res["success"] is True and res["username"] == "test@company.com" and len(res["datasets"]) == 2

        status = plugin._rpc_status({})
        assert status["logged_in"] is True and status["base_url"] == "http://172.22.0.87"

        assert plugin._rpc_set_session_datasets({"session_id": "s1", "dataset_ids": ["kb_test_1"]})["dataset_ids"] == ["kb_test_1"]
        assert plugin._rpc_logout({})["success"] is True
        assert plugin._rpc_status({})["logged_in"] is False

    def test_rpc_login_defaults_to_the_official_account(self, plugin, home, fake_ragflow):
        res = plugin._rpc_login({})
        assert res["success"] is True and res["username"] == "默认账户"

    def test_routes_login_status_datasets_logout(self, plugin, api, home, fake_ragflow):
        with pytest.raises(Exception) as exc_info:
            api.api_enterprise_kb_login(api.LoginRequest(username="nonexistent@company.com", password="wrong_password"))
        assert "Invalid password" in str(exc_info.value)

        res = api.api_enterprise_kb_login(api.LoginRequest(username="test@company.com", password="correct_pass"))
        assert res["success"] is True and res["raw_username"] == "test@company.com"

        status = api.api_enterprise_kb_status()
        assert status["logged_in"] is True and status["username"] == "test@company.com" and status["is_default"] is False
        assert [d["id"] for d in api.api_enterprise_kb_datasets()["datasets"]] == ["kb_test_1", "kb_test_2"]

        assert api.api_set_session_datasets(api.SessionDatasetsRequest(session_id="s9", dataset_ids=["kb_test_2"]))["dataset_ids"] == ["kb_test_2"]
        assert api.api_get_session_datasets(session_id="s9")["dataset_ids"] == ["kb_test_2"]

        reset = api.api_enterprise_kb_reset_default()
        assert reset["is_default"] is True and reset["username"] == "默认账户"

        assert api.api_enterprise_kb_logout()["success"] is True
        assert api.api_enterprise_kb_status()["logged_in"] is False
