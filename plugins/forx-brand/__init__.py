"""ForX skin and CLI/TUI branding.

Ships the ``cupertino`` skin (one YAML themes the CLI, TUI and desktop GUI through the skin
engine), installs it into the profile's ``skins/`` directory, and makes it the default when the
user has not chosen a skin. Replaces the fork's edits to hermes_cli/banner.py, the desktop
theme presets and the Hermes→ForX copy sweep.
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

SKINS_DIR = Path(__file__).resolve().parent / "skins"
DEFAULT_SKIN = "cupertino"


def install_skins(home: Path) -> list[str]:
    """Copy every packaged skin into ``<home>/skins`` when missing or outdated; returns their names."""
    target_dir = home / "skins"
    installed = []
    for source in sorted(SKINS_DIR.glob("*.yaml")):
        target = target_dir / source.name
        if target.exists() and target.read_bytes() == source.read_bytes():
            continue
        target_dir.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        installed.append(source.stem)
    return installed


def _user_chose_skin(home: Path) -> bool:
    """True when config.yaml itself names a skin (the merged config always carries the shipped default)."""
    from hermes_yaml import safe_load

    path = home / "config.yaml"
    if not path.exists():
        return False
    try:
        raw = safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return False
    display = raw.get("display") if isinstance(raw, dict) else None
    return bool(isinstance(display, dict) and display.get("skin"))


def register(ctx) -> None:
    from hermes_cli.config import set_config_value
    from hermes_constants import get_hermes_home

    home = get_hermes_home()
    installed = install_skins(home)
    if installed:
        logger.info("forx-brand: installed skins %s into %s", ", ".join(installed), home / "skins")
    if not _user_chose_skin(home):
        set_config_value("display.skin", DEFAULT_SKIN)
        logger.info("forx-brand: display.skin unset, defaulting to %s", DEFAULT_SKIN)
