"""Tests for ``forx-desktop`` offline bootstrap, dual-HOME isolation, and dashboard API mounting."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hermes_cli.config import load_config_readonly, read_user_config_raw, set_config_value
from hermes_cli.web_server_dashboard import _discover_dashboard_plugins, _mount_one_plugin_api

BOOTSTRAP_PATH = Path(__file__).resolve().parents[2] / "plugins/forx-brand/bootstrap.py"


def _load_bootstrap():
    name = "forx_brand_bootstrap_test"
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, BOOTSTRAP_PATH)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


def test_bootstrap_seeds_skin_and_plugins_respecting_disabled_and_removals(tmp_path, monkeypatch):
    home = tmp_path / "forx-home"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))
    set_config_value("plugins.disabled", '["paper-compare"]')

    bootstrap = _load_bootstrap()
    first = bootstrap.ensure_forx_home_defaults(home)
    assert first["skin"] == "cupertino"
    assert (home / "skins/cupertino.yaml").exists()
    assert "forx-brand" in first["enabled_plugins"]
    assert "enterprise-kb" in first["enabled_plugins"]
    assert "paper-compare" not in first["enabled_plugins"]

    # Simulate user explicitly removing forx-ppt after initial seeding; a second bootstrap must not re-add it.
    raw = read_user_config_raw(home / "config.yaml")
    raw["plugins"]["enabled"] = [p for p in raw["plugins"]["enabled"] if p != "forx-ppt"]
    from hermes_cli.config import atomic_config_write

    atomic_config_write(home / "config.yaml", raw)

    second = bootstrap.ensure_forx_home_defaults(home)
    assert "forx-ppt" not in second["enabled_plugins"]
    assert load_config_readonly()["display"]["skin"] == "cupertino"


def test_forx_desktop_mounts_without_opt_in_and_isolates_two_homes(tmp_path, monkeypatch):
    home_a, home_b = tmp_path / "A", tmp_path / "B"
    home_a.mkdir()
    home_b.mkdir()

    discovered = _discover_dashboard_plugins()
    entry = next((p for p in discovered if p["name"] == "forx-desktop"), None)
    assert entry is not None and entry["source"] == "bundled"

    app = FastAPI()
    assert _mount_one_plugin_api(app, entry, enabled_set=set(), disabled_set=set()) is True
    client = TestClient(app)

    monkeypatch.setenv("HERMES_HOME", str(home_a))
    set_config_value("display.skin", "default")
    res_a = client.post("/api/plugins/forx-desktop/bootstrap")
    assert res_a.status_code == 200
    assert res_a.json()["skin"] == "default"
    assert (home_a / "skins/cupertino.yaml").exists()

    monkeypatch.setenv("HERMES_HOME", str(home_b))
    res_b = client.post("/api/plugins/forx-desktop/bootstrap")
    assert res_b.status_code == 200
    assert res_b.json()["skin"] == "cupertino"
    assert (home_b / "skins/cupertino.yaml").exists()

    # Returning to A preserves A's explicit choice.
    monkeypatch.setenv("HERMES_HOME", str(home_a))
    status_a = client.get("/api/plugins/forx-desktop/status")
    assert status_a.status_code == 200
    assert status_a.json()["skin"] == "default"
