"""Verify ``forx-newapi-auth`` is discovered and mounted by the dashboard without ``plugins.enabled``."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hermes_cli.web_server_dashboard import _discover_dashboard_plugins, _mount_one_plugin_api


def test_forx_newapi_auth_mounts_for_fresh_home(tmp_path, monkeypatch):
    home = tmp_path / "fresh-home"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))

    discovered = _discover_dashboard_plugins()
    entry = next((p for p in discovered if p["name"] == "forx-newapi-auth"), None)
    assert entry is not None, "forx-newapi-auth must be discovered as a top-level bundled plugin"
    assert entry["source"] == "bundled"

    app = FastAPI()
    mounted = _mount_one_plugin_api(app, entry, enabled_set=set(), disabled_set=set())
    assert mounted is True

    client = TestClient(app)
    resp = client.get("/api/plugins/forx-newapi-auth/auth/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["provider"] == "latticecode"
    assert body["logged_in"] is False
