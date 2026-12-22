"""The ForX launcher maps FORX_HOME onto HERMES_HOME for the upstream ``hermes`` entry point."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts/forx"


@pytest.mark.platforms("windows")
def test_windows_launcher_maps_forx_home(tmp_path):
    stub = tmp_path / "bin"
    stub.mkdir()
    (stub / "hermes.cmd").write_text("@echo off\necho HOME=%HERMES_HOME%\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("HERMES_HOME", "FORX_HOME")}
    env["PATH"] = f"{stub};{env.get('PATH', '')}"

    def run(extra):
        return subprocess.check_output(
            ["cmd", "/c", str(SCRIPTS / "forx.cmd")], env={**env, **extra}, text=True, timeout=30,
        ).strip()

    assert run({"FORX_HOME": r"C:\forx-data", "HERMES_HOME": r"C:\ignored"}) == "HOME=C:\\forx-data"
    assert run({"HERMES_HOME": r"C:\explicit"}) == "HOME=C:\\explicit"
    assert run({}) == "HOME=" + os.path.join(os.environ["USERPROFILE"], ".forx")


@pytest.mark.platforms("not windows")
def test_posix_launcher_maps_forx_home(tmp_path):
    stub = tmp_path / "bin"
    stub.mkdir()
    (stub / "hermes").write_text('#!/bin/sh\necho "HOME=$HERMES_HOME"\n', encoding="utf-8")
    (stub / "hermes").chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in ("HERMES_HOME", "FORX_HOME")}
    env["PATH"] = f"{stub}:{env.get('PATH', '')}"
    env["HOME"] = str(tmp_path / "home")

    def run(extra):
        return subprocess.check_output(
            ["sh", str(SCRIPTS / "forx")], env={**env, **extra}, text=True, timeout=30,
        ).strip()

    assert run({"FORX_HOME": "/tmp/forx-data", "HERMES_HOME": "/tmp/ignored"}) == "HOME=/tmp/forx-data"
    assert run({"HERMES_HOME": "/tmp/explicit"}) == "HOME=/tmp/explicit"
    default = "Library/Application Support/forx" if sys.platform == "darwin" else ".forx"
    assert run({}) == f"HOME={tmp_path / 'home' / default}"
