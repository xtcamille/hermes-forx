@echo off
rem ForX launcher: hand the upstream `hermes` entry point the ForX home, then get out of the way.
rem FORX_HOME wins; else an explicit HERMES_HOME is respected; else the ForX default.
if defined FORX_HOME set "HERMES_HOME=%FORX_HOME%"
if not defined HERMES_HOME set "HERMES_HOME=%USERPROFILE%\.forx"
set "_FORX_REPO=%~dp0..\.."
set "_FORX_BOOT=%_FORX_REPO%\plugins\forx-brand\bootstrap.py"
if not defined FORX_SKIP_BOOTSTRAP if not exist "%HERMES_HOME%\config.yaml" if exist "%_FORX_BOOT%" (
  python -c "import os,sys,importlib.util; sys.path.insert(0, os.path.abspath(r'%_FORX_REPO%')); s=importlib.util.spec_from_file_location('_b', r'%_FORX_BOOT%'); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); m.ensure_forx_home_defaults()" >nul 2>&1
)
hermes %*
