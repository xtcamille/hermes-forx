"""Offline ForX home bootstrap shared by ``forx-brand``, ``forx-desktop``, and ``scripts/forx``.

Installs the ``cupertino`` skin, sets ``display.skin = cupertino`` when unset in raw
``config.yaml``, and seeds default bundled ForX ``standalone`` plugins into ``plugins.enabled``
once per home (tracked via ``_forx_default_plugins_seeded`` so explicit user disables or removals
stick across restarts). Performs zero network I/O.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

DEFAULT_FORX_PLUGINS: tuple[str, ...] = (
    "forx-brand",
    "enterprise-kb",
    "forx-ppt",
    "forx-publisher",
    "forx-context",
    "paper-compare",
)
SEEDED_KEY = "_forx_default_plugins_seeded"


def _brand_module():
    name = "forx_brand_skin_helper"
    mod = sys.modules.get(name)
    if mod is None:
        init_path = Path(__file__).resolve().parent / "__init__.py"
        spec = importlib.util.spec_from_file_location(name, init_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Unable to load forx-brand from {init_path}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


def ensure_forx_home_defaults(home: Path | None = None) -> dict[str, Any]:
    """Ensure ``home`` has the Cupertino skin and default ForX standalone plugins enabled."""
    from hermes_cli.config import atomic_config_write, read_user_config_raw
    from hermes_constants import get_hermes_home

    target_home = Path(home) if home is not None else get_hermes_home()
    target_home.mkdir(parents=True, exist_ok=True)

    brand = _brand_module()
    skins_installed = brand.install_skins(target_home)

    config_path = target_home / "config.yaml"
    raw = read_user_config_raw(config_path)
    changed = False
    skin_defaulted = False
    plugins_seeded: list[str] = []

    display = raw.get("display")
    if not (isinstance(display, dict) and display.get("skin")):
        if not isinstance(display, dict):
            display = {}
            raw["display"] = display
        display["skin"] = brand.DEFAULT_SKIN
        skin_defaulted = True
        changed = True

    already_seeded = raw.get(SEEDED_KEY)
    seeded_set = {str(x) for x in already_seeded} if isinstance(already_seeded, list) else set()
    pending = [p for p in DEFAULT_FORX_PLUGINS if p not in seeded_set]

    if pending:
        plugins_cfg = raw.get("plugins")
        if not isinstance(plugins_cfg, dict):
            plugins_cfg = {}
            raw["plugins"] = plugins_cfg
        enabled = plugins_cfg.get("enabled")
        enabled_list = [str(x) for x in enabled] if isinstance(enabled, list) else []
        disabled = plugins_cfg.get("disabled")
        disabled_set = {str(x) for x in disabled} if isinstance(disabled, list) else set()

        for plugin_name in pending:
            if plugin_name not in disabled_set and plugin_name not in enabled_list:
                enabled_list.append(plugin_name)
                plugins_seeded.append(plugin_name)
            seeded_set.add(plugin_name)

        plugins_cfg["enabled"] = enabled_list
        raw[SEEDED_KEY] = [p for p in DEFAULT_FORX_PLUGINS if p in seeded_set]
        changed = True

    if changed:
        atomic_config_write(config_path, raw)

    return {
        "home": str(target_home),
        "skins_installed": skins_installed,
        "skin_defaulted": skin_defaulted,
        "plugins_seeded": plugins_seeded,
        "skin": raw.get("display", {}).get("skin", brand.DEFAULT_SKIN)
        if isinstance(raw.get("display"), dict)
        else brand.DEFAULT_SKIN,
        "enabled_plugins": list(raw.get("plugins", {}).get("enabled", []))
        if isinstance(raw.get("plugins"), dict)
        else [],
    }
