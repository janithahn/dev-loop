"""v0.4.25 B1 and B5: the hooks act only where the plugin is used, and start Python once.

Installed at user scope, the plugin's hooks ran in a project that does not use dev-loop and refused
an ordinary command there. Every hooks.json command now starts through bin/dl-hook, the one shared
check: no dev-loop.yaml at the git top level of the hook's working folder (else in that folder)
-> exit 0 at once, no output. Each hook is run here as hooks.json writes it, with an event its
guard would refuse. bin/dl-python trusts a ready venv's interpreter without a run-proof (B5).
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
COMMANDS = sorted({(event, hook["command"]) for event, groups in HOOKS.items()
                   for group in groups for hook in group["hooks"]})
REFUSED = {  # a background push of the integration branch: every Bash guard would speak
    "tool_name": "Bash", "hook_event_name": "PreToolUse", "permission_mode": "bypassPermissions",
    "tool_input": {"command": "git push --force origin main &", "run_in_background": True},
}

BOOTSTRAP = 'bash "${CLAUDE_PLUGIN_ROOT}/bin/dl-bootstrap" >&2; '

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is absent")


def project(tmp_path: Path, *, used: bool) -> Path:
    root = tmp_path / "project"
    (root / "sub").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)  # noqa: S603, S607
    if used:
        (root / "dev-loop.yaml").write_text("version: 1\n", encoding="utf-8")
    return root


def run(command: str, cwd: Path, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_")}
    env |= {"CLAUDE_PLUGIN_ROOT": str(PLUGIN), "CLAUDE_PLUGIN_DATA": str(tmp_path / "data"),
            "CLAUDE_PROJECT_DIR": str(cwd), "DEV_LOOP_ROLE": "builder",
            "CLAUDE_CODE_ENTRYPOINT": "sdk-cli", "DL_BOOTSTRAP_TIMEOUT": "1"}
    event = {**REFUSED, "cwd": str(cwd), "session_id": "s1"}
    return subprocess.run(["bash", "-c", command], cwd=cwd, env=env,  # noqa: S603, S607
                          input=json.dumps(event), capture_output=True, text=True, check=False,
                          timeout=60)


@pytest.mark.parametrize(("event", "command"), COMMANDS)
def test_a_project_without_dev_loop_yaml_runs_no_hook(
        tmp_path: Path, event: str, command: str) -> None:
    root = project(tmp_path, used=False)
    command = command.removeprefix(BOOTSTRAP)  # 0.4.25 F2: the plugin's venv, built everywhere
    for where in (root, root / "sub"):
        done = run(command, where, tmp_path)
        assert (done.returncode, done.stdout, done.stderr) == (0, "", ""), (event, command, done)
    assert not (tmp_path / "data").exists(), "the bootstrap ran in a project that is not ours"


def test_outside_git_the_working_folder_is_the_project(tmp_path: Path) -> None:
    gate = PLUGIN / "bin" / "dl-hook"
    plain = tmp_path / "plain"
    plain.mkdir()
    said = ["sh", str(gate), "echo", "ran"]
    off = subprocess.run(said, cwd=plain, capture_output=True, text=True, check=True)  # noqa: S603
    (plain / "dev-loop.yaml").write_text("version: 1\n", encoding="utf-8")
    on = subprocess.run(said, cwd=plain, capture_output=True, text=True, check=True)  # noqa: S603
    assert (off.stdout, on.stdout) == ("", "ran\n")


def test_every_hook_starts_through_the_one_check() -> None:
    for _, command in COMMANDS:
        parts = command.removeprefix(BOOTSTRAP).split("; ")  # F2: the bootstrap is not gated
        assert all(p.startswith('sh "${CLAUDE_PLUGIN_ROOT}/bin/dl-hook" ')
                   or p.startswith('DL_GUARD=') and ' sh "${CLAUDE_PLUGIN_ROOT}/bin/dl-hook" ' in p
                   for p in parts), command


def test_a_project_that_uses_dev_loop_is_still_guarded(tmp_path: Path) -> None:
    root = project(tmp_path, used=True)
    rules = next(c for _, c in COMMANDS if "rules-guard.py" in c)
    done = run(rules, root / "sub", tmp_path)
    assert done.returncode == 2 and "background" in done.stderr, done


def test_a_ready_venv_interpreter_starts_once(tmp_path: Path) -> None:
    log = tmp_path / "started"
    python = tmp_path / "data" / "venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(f'#!/bin/sh\necho "$@" >>"{log}"\necho ran\n', encoding="utf-8")
    python.chmod(0o755)
    (python.parents[1] / ".ready").touch()
    env = os.environ | {"CLAUDE_PLUGIN_DATA": str(tmp_path / "data")}
    launcher = ["bash", str(PLUGIN / "bin" / "dl-python"), "hook.py"]
    done = subprocess.run(launcher, env=env,  # noqa: S603
                          capture_output=True, text=True, check=False, timeout=30)
    assert (done.returncode, done.stdout) == (0, "ran\n"), done
    assert log.read_text(encoding="utf-8") == "hook.py\n"  # no `-S -c ''` proof run first


def test_the_files_are_neutral() -> None:
    assert check([PLUGIN / "tests" / "test_hook_scope.py", PLUGIN / "bin" / "dl-hook"]) == []
