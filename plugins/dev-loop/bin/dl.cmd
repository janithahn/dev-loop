@echo off
rem The `dl` launcher for PowerShell and cmd on Windows (PATHEXT finds it as `dl`). It runs what
rem bin/dl runs: the plugin's venv Python on the source in this plugin folder, every argument
rem passed through, its exit code kept. Before dl-bootstrap made the venv it says how to build
rem it and exits 1: a bare `bash` here is WSL's (System32) or none, never Git Bash.
rem No ( ... ) blocks: a path such as "Program Files (x86)" would end one early.
setlocal
set "root=%CLAUDE_PLUGIN_ROOT%"
if not defined root set "root=%~dp0.."
set "mine=plugins\data\dev-loop-dev-loop"
set "data=%CLAUDE_PLUGIN_DATA%"
if not defined data if defined CLAUDE_CONFIG_DIR set "data=%CLAUDE_CONFIG_DIR%\%mine%"
if not defined data set "data=%USERPROFILE%\.claude\%mine%"
set "venv=%data%\venv"
if not exist "%venv%\.ready" goto unbuilt
if not exist "%venv%\Scripts\python.exe" goto unbuilt
if defined PYTHONPATH set "PYTHONPATH=%root%\src;%PYTHONPATH%"
if not defined PYTHONPATH set "PYTHONPATH=%root%\src"
"%venv%\Scripts\python.exe" -m dev_loop %*
exit /b %errorlevel%
:unbuilt
>&2 echo dl: the plugin environment is not built; start a new Claude Code session, which runs bin\dl-bootstrap, or run bin/dl-bootstrap from Git Bash, then dl doctor
exit /b 1
