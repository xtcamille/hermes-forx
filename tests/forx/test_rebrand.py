"""The ForX brand overlay stamps the identity onto a working copy of apps/desktop and never
needs a committed change: `check` passes on the upstream tree and fails once `apply` ran."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/forx/rebrand.mjs"
TARGETS = ("apps/desktop/product-identity.cjs", "apps/desktop/scripts/set-exe-identity.mjs", "apps/desktop/package.json")


def _node(mode: str, root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["node", str(SCRIPT), mode, "--root", str(root)],
                          capture_output=True, text=True, timeout=120)


@pytest.fixture
def repo(tmp_path):
    """A working copy with upstream's identity files and the ForX brand pack."""
    for rel in TARGETS:
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, dest)
    # product-identity.cjs reads the MSIX helper; a stub keeps the load probe honest in the partial tree.
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/msix-shared.mjs").write_text("export const channelBuildRequest = () => null\n", encoding="utf-8")
    shutil.copytree(ROOT / "branding/forx", tmp_path / "branding/forx")
    return tmp_path


def test_check_passes_on_the_upstream_tree(repo):
    result = _node("check", repo)
    assert result.returncode == 0, result.stderr
    assert "unbranded" in result.stdout


def test_apply_stamps_the_identity_and_check_catches_it(repo):
    result = _node("apply", repo)
    assert result.returncode == 0, result.stderr
    assert "ForX (com.zkjg.forx)" in result.stdout
    assert "ForX com.zkjg.forx.forx" in result.stdout

    identity = repo / "apps/desktop/product-identity.cjs"
    probe = subprocess.run(["node", "-e", f"const id = require({json.dumps(str(identity))}); console.log(id.displayName, id.appId, id.cliName)"],
                           capture_output=True, text=True, timeout=60)
    assert probe.stdout.split() == ["ForX", "com.zkjg.forx.forx", "forx"]

    exe = (repo / "apps/desktop/scripts/set-exe-identity.mjs").read_text(encoding="utf-8")
    assert "ProductName: \"ForX\"" in exe and "CompanyName: \"ForX\"" in exe and "Nous Research" not in exe

    pkg = json.loads((repo / "apps/desktop/package.json").read_text(encoding="utf-8"))
    assert pkg["name"] == "forx" and pkg["productName"] == "ForX"
    assert (repo / "apps/desktop/assets/icon.ico").read_bytes() == (ROOT / "branding/forx/icons/icon.ico").read_bytes()

    # The committed tree must never carry this state.
    check = _node("check", repo)
    assert check.returncode == 1
    assert "brand patches" in check.stderr


def test_apply_is_idempotent(repo):
    assert _node("apply", repo).returncode == 0
    again = _node("apply", repo)
    assert again.returncode == 0, again.stderr
    assert "already carries" in again.stdout


def test_the_committed_tree_is_unbranded():
    """Zero-diff guard for the real checkout: upstream's identity files are untouched."""
    result = _node("check", ROOT)
    assert result.returncode == 0, result.stderr
