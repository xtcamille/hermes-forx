"""The ForX brand overlay stamps the identity, Windows installer target, and desktop plugins
onto a working copy of apps/desktop and never needs a committed change: `check` passes on the
upstream tree and fails once `apply` ran."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/forx/rebrand.mjs"
TARGETS = (
    "apps/desktop/product-identity.cjs",
    "apps/desktop/scripts/set-exe-identity.mjs",
    "apps/desktop/package.json",
    "apps/desktop/electron-builder.config.cjs",
    "apps/desktop/scripts/run-electron-builder.mjs",
    "apps/desktop/scripts/prepare-packaging-tools.mjs",
    "apps/desktop/index.html",
    "apps/desktop/public/apple-touch-icon.png",
    "web/index.html",
    "web/public/favicon.ico",
)


def _node(mode: str, root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["node", str(SCRIPT), mode, "--root", str(root)],
                          capture_output=True, text=True, timeout=120)


@pytest.fixture
def repo(tmp_path):
    """A working copy with upstream's identity/builder files, desktop plugin sources, and the ForX brand pack."""
    for rel in TARGETS:
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, dest)
    # product-identity.cjs reads the MSIX helper; a stub keeps the load probe honest in the partial tree.
    (tmp_path / "scripts").mkdir(exist_ok=True)
    (tmp_path / "scripts/msix-shared.mjs").write_text("export const channelBuildRequest = () => null\n", encoding="utf-8")
    shutil.copytree(ROOT / "branding/forx", tmp_path / "branding/forx")
    brand = json.loads((ROOT / "branding/forx/rebrand.json").read_text(encoding="utf-8"))
    for rel_src in brand["desktopPlugins"].values():
        src = tmp_path / rel_src
        src.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel_src, src)
    return tmp_path


def test_check_passes_on_the_upstream_tree(repo):
    result = _node("check", repo)
    assert result.returncode == 0, result.stderr
    assert "unbranded" in result.stdout


def test_apply_stamps_identity_builder_and_desktop_plugins(repo):
    result = _node("apply", repo)
    assert result.returncode == 0, result.stderr
    assert "ForX (com.zkjg.forx, win=nsis" in result.stdout
    assert "ForX com.zkjg.forx.forx" in result.stdout

    identity = repo / "apps/desktop/product-identity.cjs"
    probe = subprocess.run(["node", "-e", f"const id = require({json.dumps(str(identity))}); console.log(id.displayName, id.appId, id.cliName)"],
                           capture_output=True, text=True, timeout=60)
    assert probe.stdout.split() == ["ForX", "com.zkjg.forx.forx", "forx"]

    exe = (repo / "apps/desktop/scripts/set-exe-identity.mjs").read_text(encoding="utf-8")
    assert "ProductName: \"ForX\"" in exe and "CompanyName: \"ForX\"" in exe and "Nous Research" not in exe

    pkg = json.loads((repo / "apps/desktop/package.json").read_text(encoding="utf-8"))
    assert pkg["name"] == "forx" and pkg["productName"] == "ForX"
    assert pkg["author"] == "ForX" and pkg["description"] == "ForX Agent"
    assert (repo / "apps/desktop/assets/icon.ico").read_bytes() == (ROOT / "branding/forx/icons/icon.ico").read_bytes()
    assert (repo / "apps/desktop/public/apple-touch-icon.png").read_bytes() == (ROOT / "branding/forx/icons/icon.png").read_bytes()
    assert (repo / "web/public/favicon.ico").read_bytes() == (ROOT / "branding/forx/icons/icon.ico").read_bytes()
    assert "<title>ForX</title>" in (repo / "apps/desktop/index.html").read_text(encoding="utf-8")
    assert "<title>ForX Agent - Dashboard</title>" in (repo / "web/index.html").read_text(encoding="utf-8")

    builder = (repo / "apps/desktop/electron-builder.config.cjs").read_text(encoding="utf-8")
    assert "publish: null," in builder
    assert "target: [\"nsis\"]" in builder
    assert "toolsets: { nsis: '0.0.0' }" in builder
    assert "oneClick: false" in builder
    assert "title: \"ForX Installer\"" in builder
    assert "maintainer: \"ForX <support@zkjg.com>\"" in builder

    assert "'nsis'" in (repo / "apps/desktop/scripts/run-electron-builder.mjs").read_text(encoding="utf-8")
    prep = (repo / "apps/desktop/scripts/prepare-packaging-tools.mjs").read_text(encoding="utf-8")
    assert "'nsis'" in prep and prep.startswith("#!/usr/bin/env node\n")
    for rel in TARGETS:
        if rel.endswith((".js", ".cjs", ".mjs")):
            chk = subprocess.run(["node", "--check", str(repo / rel)], capture_output=True, text=True, timeout=30)
            assert chk.returncode == 0, f"{rel}: {chk.stderr}"

    brand = json.loads((ROOT / "branding/forx/rebrand.json").read_text(encoding="utf-8"))
    for name in brand["desktopPlugins"]:
        injected = repo / "apps/desktop/src/plugins" / name / "plugin.js"
        assert injected.exists()
        assert "[forx-rebrand]" in injected.read_text(encoding="utf-8")

    # The committed tree must never carry this state.
    check = _node("check", repo)
    assert check.returncode == 1
    assert "brand patches" in check.stderr


def test_apply_is_idempotent(repo):
    assert _node("apply", repo).returncode == 0
    again = _node("apply", repo)
    assert again.returncode == 0, again.stderr
    assert "already carries" in again.stdout
    assert "plugins=0" in again.stdout


def test_the_committed_tree_is_unbranded():
    """Zero-diff guard for the real checkout: upstream's identity files are untouched."""
    result = _node("check", ROOT)
    assert result.returncode == 0, result.stderr
