"""The forx-brand plugin installs the cupertino skin into the profile and makes it the default
only when the user has not chosen a skin; the skin engine then themes CLI, TUI and desktop."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from hermes_yaml import safe_load as _yaml_safe_load

PLUGIN = Path(__file__).resolve().parents[2] / "plugins/forx-brand"


@pytest.fixture(scope="module")
def plugin():
    spec = importlib.util.spec_from_file_location("forx_brand_under_test", PLUGIN / "__init__.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["forx_brand_under_test"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    return tmp_path


def test_skin_file_is_complete_against_the_template():
    template = _yaml_safe_load((Path(__file__).resolve().parents[2] / "skills/autonomous-ai-agents/hermes-agent/templates/skin.yaml").read_text(encoding="utf-8"))
    skin = _yaml_safe_load((PLUGIN / "skins/cupertino.yaml").read_text(encoding="utf-8"))
    assert skin["name"] == "cupertino"
    missing = set(template["colors"]) - set(skin["colors"])
    assert not missing, f"skin is missing color keys: {sorted(missing)}"
    assert skin["branding"]["agent_name"] == "ForX"


def test_install_is_idempotent_and_the_engine_loads_it(plugin, home):
    assert plugin.install_skins(home) == ["cupertino"]
    assert plugin.install_skins(home) == []
    assert (home / "skins/cupertino.yaml").read_bytes() == (PLUGIN / "skins/cupertino.yaml").read_bytes()

    from hermes_cli.skin_engine import list_skins, load_skin

    assert "cupertino" in [row["name"] for row in list_skins()]
    skin = load_skin("cupertino")
    assert skin.name == "cupertino"
    assert skin.get_color("ui_accent") == "#0071e3"
    assert skin.get_branding("agent_name") == "ForX"


def test_register_defaults_the_skin_when_unset(plugin, home):
    from hermes_cli.config import load_config_readonly

    plugin.register(None)
    assert load_config_readonly()["display"]["skin"] == "cupertino"
    assert (home / "skins/cupertino.yaml").exists()


def test_register_keeps_a_users_choice(plugin, home):
    from hermes_cli.config import load_config_readonly, set_config_value

    set_config_value("display.skin", "default")
    plugin.register(None)
    assert load_config_readonly()["display"]["skin"] == "default"
