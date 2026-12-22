@echo off
rem ForX launcher: hand the upstream `hermes` entry point the ForX home, then get out of the way.
rem FORX_HOME wins; else an explicit HERMES_HOME is respected; else the ForX default.
if defined FORX_HOME set "HERMES_HOME=%FORX_HOME%"
if not defined HERMES_HOME set "HERMES_HOME=%USERPROFILE%\.forx"
hermes %*
