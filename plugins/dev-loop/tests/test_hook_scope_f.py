"""v0.4.25 part F (F2-F4): the gate builds the plugin's venv everywhere, finds the project the way
the guards do, and a law guard whose ready venv cannot start refuses.

F2: the venv belongs to the plugin, so `dl-bootstrap` runs with no dev-loop.yaml (`/dev-loop:init`
needs it on a machine whose python3 lacks PyYAML); every other hook stays behind bin/dl-hook.
F3: bin/dl-hook acts when either the cwd's git top level or $CLAUDE_PROJECT_DIR holds
dev-loop.yaml, as config.project_root() and the guards read it (a submodule, an older worktree).
F4: with DL_GUARD set, bin/dl-python runs the venv interpreter without exec and maps an exit other
than 0 or 2 to the DECISIONS.md D3 answer: exit 2 and one stderr line.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from test_neutral import check

PLUGIN = Path(__file__).resolve().parents[1]
HOOKS = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
GATE = 'sh "${CLAUDE_PLUGIN_ROOT}/bin/dl-hook" '
BOOT = 'bash "${CLAUDE_PLUGIN_ROOT}/bin/dl-bootstrap" >&2; '

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is absent")


def test_the_bootstrap_is_not_gated_and_every_other_hook_is() -> None:
    (start,) = [h["command"] for g in HOOKS["SessionStart"] for h in g["hooks"]
                if "dl-bootstrap" in h["command"]]
    assert start.startswith(BOOT), start
    rest = start.removeprefix(BOOT)
    assert rest.startswith(GATE) and "dl-bootstrap" not in rest, start
    every = [h["command"] for groups in HOOKS.values() for g in groups for h in g["hooks"]]
    for command in every:
        for part in command.removeprefix(BOOT).split("; "):
            assert part.startswith(GATE) or part.startswith("DL_GUARD=") and f" {GATE}" in part


def gate(cwd: Path, project_dir: Path | None) -> str:
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    if project_dir is not None:
        env["CLAUDE_PROJECT_DIR"] = str(project_dir)
    done = subprocess.run(["sh", str(PLUGIN / "bin" / "dl-hook"), "echo", "ran"],  # noqa: S603
                          cwd=cwd, env=env, capture_output=True, text=True, check=True)
    return done.stdout


def repo(path: Path, *, used: bool) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)  # noqa: S603, S607
    if used:
        (path / "dev-loop.yaml").write_text("version: 1\n", encoding="utf-8")
    return path


@needs_git
def test_a_nested_repo_of_a_dev_loop_project_is_guarded(tmp_path: Path) -> None:
    root = repo(tmp_path / "project", used=True)
    sub = repo(root / "vendor" / "sub", used=False)
    assert gate(sub, root) == "ran\n"
    assert gate(sub, None) == ""  # neither place holds dev-loop.yaml: silent


@needs_git
def test_a_worktree_without_dev_loop_yaml_is_guarded_by_the_project_dir(tmp_path: Path) -> None:
    root = repo(tmp_path / "project", used=True)
    older = repo(tmp_path / "worktree", used=False)  # made before dev-loop.yaml was committed
    assert gate(older, root) == "ran\n"
    assert gate(root, tmp_path / "elsewhere") == "ran\n"  # the cwd's top level still counts


def venv_python(data: Path, body: str) -> Path:
    python = data / "venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    python.chmod(0o755)
    (data / "venv" / ".ready").touch()
    return python


def launch(data: Path, guard: str | None, event: str) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "DL_GUARD"}
    env |= {"CLAUDE_PLUGIN_DATA": str(data), "CLAUDE_PLUGIN_ROOT": str(PLUGIN)}
    if guard:
        env["DL_GUARD"] = guard
    return subprocess.run(["bash", str(PLUGIN / "bin" / "dl-python"), "hook.py"],  # noqa: S603
                          env=env, input=event, capture_output=True, text=True, check=False,
                          timeout=30)


def test_a_guard_whose_venv_cannot_start_refuses(tmp_path: Path) -> None:
    venv_python(tmp_path, "echo 'failed to start: base Python is gone' >&2; exit 103")
    done = launch(tmp_path, "brief-contract", '{"tool_name": "Agent"}')
    assert done.returncode == 2, done
    line = done.stderr.splitlines()[-1]
    assert line.startswith("brief-contract: cannot check: ") and "103" in line, line
    assert "dl doctor" in line, line


def test_a_guards_venv_still_reads_the_event_and_answers(tmp_path: Path) -> None:
    venv_python(tmp_path, 'cat; echo " seen"; echo "$@" >&2; exit 2')
    done = launch(tmp_path, "brief-contract", '{"tool_name": "Agent"}')
    assert (done.returncode, done.stdout) == (2, '{"tool_name": "Agent"} seen\n'), done
    assert done.stderr == "hook.py\n"
    allowed = launch(tmp_path, "rules-guard", "{}")
    assert allowed.returncode == 2  # the stub's own exit 2 is the guard's answer


def test_without_a_guard_the_venv_exit_passes_through(tmp_path: Path) -> None:
    venv_python(tmp_path, "exit 103")
    assert launch(tmp_path, None, "{}").returncode == 103  # noqa: PLR2004 - exec, as before


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__), PLUGIN / "bin" / "dl-hook", PLUGIN / "bin" / "dl-python"]) == []
