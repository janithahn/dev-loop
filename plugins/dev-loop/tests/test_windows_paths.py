"""v0.4.26: `dl` started from `dl` on Windows (Git Bash) finds its own source.

A field run on Windows: `dl doctor`'s hook self-test and `dl ci size-cap` both start a nested
`dl`, which failed with "No module named dev_loop". Two causes, each pinned here: the parent never
shed its own `src` from PYTHONPATH (it held C:/x/src, the resolved path is C:\\x\\src), and
bin/dl joined the inherited value with ':', which Windows Python does not split on. bin/dl now
hands its src in through a variable of its own (DL_SRC) and leaves PYTHONPATH as the shell hands
it on. Also `dl ci hooks-selftest` ran each hook with shell=True, which is cmd.exe on Windows, so
`${CLAUDE_PLUGIN_ROOT}` never expanded: it now runs them with bash, as Claude Code does.
Run: python -m pytest test_windows_paths.py -q (from the plugin's tests folder).
"""

from __future__ import annotations

import json
import ntpath
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest
from dev_loop import __main__ as main
from dev_loop.ci import steps

PLUGIN = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(("old", "new"), [("/", "\\"), ("\\", "/")])
def test_the_plugin_src_is_shed_whichever_slash_windows_spells_it_with(
        monkeypatch: pytest.MonkeyPatch, old: str, new: str) -> None:
    own = str(Path(main.__file__).resolve().parent.parent)
    spelled = own.replace(old, new)
    if spelled == own:  # this host spells it the other way: the other case pins it
        pytest.skip("same spelling on this host")
    windows = types.SimpleNamespace(path=ntpath, pathsep=";", environ={"PYTHONPATH": spelled})
    monkeypatch.setattr(main, "os", windows)
    main.shed_plugin_path()
    assert "PYTHONPATH" not in windows.environ


def test_a_user_pythonpath_is_kept_beside_the_shed_src(monkeypatch: pytest.MonkeyPatch) -> None:
    own = str(Path(main.__file__).resolve().parent.parent)
    windows = types.SimpleNamespace(path=ntpath, pathsep=";",
                                    environ={"PYTHONPATH": f"{own};C:\\mine"})
    monkeypatch.setattr(main, "os", windows)
    main.shed_plugin_path()
    assert windows.environ["PYTHONPATH"] == "C:\\mine"


def tool(folder: Path, name: str, body: str) -> None:
    path = folder / name
    path.write_text(f"#!/bin/sh\n{body}\n", "utf-8")
    path.chmod(0o755)


@pytest.mark.skipif(os.name == "nt", reason="the fake Python is an sh script on PATH")
@pytest.mark.parametrize("value", ["/c/work/a:/c/work/b", "src:/c/work/a", "C:\\mine",
                                   "//server/lib;C:\\x", ""])
def test_the_launcher_hands_pythonpath_on_untouched(tmp_path: Path, value: str) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    tool(bin_dir, "python", '[ "$1" = -c ] && [ "$2" = "import yaml" ] && exit 0\n'
                            'printf "%s\\n" "$DL_SRC" "${PYTHONPATH-unset}"')
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_ROOT"}
    env |= {"PATH": f"{bin_dir}:{os.environ['PATH']}", "DL_PYTHON": "python",
            "CLAUDE_PLUGIN_DATA": str(tmp_path / "data"), "PYTHONPATH": value}
    done = subprocess.run(["bash", str(PLUGIN / "bin" / "dl"), "doctor"], env=env,
                          capture_output=True, text=True, check=False, timeout=30)
    assert done.stdout.splitlines() == [f"{PLUGIN}/src", value], done


def test_dl_runs_with_a_pythonpath_that_names_nothing(tmp_path: Path) -> None:
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_ROOT"}
    env |= {"DL_PYTHON": sys.executable, "CLAUDE_PLUGIN_DATA": str(tmp_path / "data"),
            "PYTHONPATH": "C;/nowhere:/no-src"}
    done = subprocess.run(["bash", str(PLUGIN / "bin" / "dl"), "--version"], env=env,
                          capture_output=True, text=True, check=False, timeout=60)
    assert (done.returncode, done.stdout.split()[0]) == (0, "dl"), done


def test_the_hooks_selftest_runs_each_hook_with_bash(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    plugin = tmp_path / "plugin"
    (plugin / "hooks").mkdir(parents=True)
    hook = {"type": "command", "command": 'test -n "${CLAUDE_PLUGIN_ROOT}" # /hooks/x.sh'}
    hooks = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [hook]}]}}
    (plugin / "hooks" / "hooks.json").write_text(json.dumps(hooks), "utf-8")
    monkeypatch.setattr(steps, "plugin_root", lambda: plugin)
    seen: list[tuple[object, dict[str, object]]] = []
    real = subprocess.run

    def spy(args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append((args, kwargs))
        return real(args, **kwargs)  # type: ignore[call-overload, no-any-return]

    monkeypatch.setattr(steps.subprocess, "run", spy)
    assert steps.hooks_selftest(tmp_path) == 0
    ((args, kwargs),) = seen
    assert args == ["bash", "-c", hook["command"]] and not kwargs.get("shell"), seen
