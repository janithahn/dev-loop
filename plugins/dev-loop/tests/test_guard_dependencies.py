"""v0.4.24 part D: a law guard that cannot run its check for want of a dependency never passes in
silence. The branch guard, the rules guard and the brief contract refuse with one line naming the
fix; the context gate refuses a subagent's call and stays open, loud, for a main session (it must
keep a shell to run the bootstrap); the rules guard's CI-only check, which every Bash call reaches,
stays open and loud for the same reason. "No PyYAML" is a plugin venv folder holding none, under
`python -S` (as test_hook_venv.py does); "no Python" is a launcher that finds none.
Run: python -m pytest test_guard_dependencies.py -q (from the plugin's tests folder).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_dev_loop_context_gate import at_context, denied, event, finish, hook
from test_dev_loop_fixtures import Tree
from test_neutral import check

PLUGIN = Path(__file__).resolve().parents[1]
FIX = "dl doctor"


def no_yaml(tmp_path: Path, name: str, event: dict[str, object],
            config: str = "") -> subprocess.CompletedProcess[str]:
    """Run a Python hook as `python -S` with an empty plugin venv: PyYAML cannot be imported.

    Outside CI on every machine: a CI runner sets `CI`, which skips the CI-only check outright.
    """
    root, data = tmp_path / "repo", tmp_path / "data"
    (data / "venv").mkdir(parents=True, exist_ok=True)
    root.mkdir(exist_ok=True)
    (root / "dev-loop.yaml").write_text(f"version: 1\n{config}\n", "utf-8")
    env = os.environ | {"CLAUDE_PROJECT_DIR": str(root), "CLAUDE_PLUGIN_DATA": str(data),
                        "HOME": str(tmp_path / "home"), "PYTHONNOUSERSITE": "1"}
    for key in ("DEV_LOOP_ROLE", "CI", "TF_BUILD", "PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    hidden = subprocess.run([sys.executable, "-S", "-c", "import yaml"],  # noqa: S603
                            capture_output=True, check=False, timeout=60, env=env)
    assert hidden.returncode != 0, "PyYAML still imports under python -S: the simulation leaks"
    return subprocess.run(  # noqa: S603 - this interpreter and our own hook
        [sys.executable, "-S", str(PLUGIN / "hooks" / name)], input=json.dumps(event | {
            "cwd": str(root)}), capture_output=True, text=True, check=False, timeout=60, env=env)


def refused(done: subprocess.CompletedProcess[str], hook_name: str) -> str:
    assert done.returncode == 2, done  # noqa: PLR2004 - a hook's "blocked"
    (line,) = done.stderr.splitlines()
    assert line.startswith(f"{hook_name}: ") and "PyYAML" in line and FIX in line, line
    return line


def test_the_brief_contract_refuses_when_it_cannot_load_the_config(tmp_path: Path) -> None:
    brief = {"prompt": "## Goal\nx\n", "subagent_type": "dev-loop:builder"}
    done = no_yaml(tmp_path, "brief-contract.py", {"tool_name": "Agent", "tool_input": brief})
    refused(done, "brief-contract")


def test_the_rules_guard_refuses_an_edit_of_a_record_it_cannot_place(tmp_path: Path) -> None:
    record = tmp_path / "repo" / ".dev-loop" / "changes" / "c" / "records.jsonl"
    call = {"file_path": str(record), "old_string": "a", "new_string": "b"}
    done = no_yaml(tmp_path, "rules-guard.py", {"tool_name": "Edit", "tool_input": call})
    refused(done, "rules-guard")


def test_the_rules_guards_ci_only_check_stays_open_and_loud(tmp_path: Path) -> None:
    """Every Bash call reaches the CI-only check: refusing would leave no shell to fix it with."""
    call = {"command": "ls"}
    done = no_yaml(tmp_path, "rules-guard.py", {"tool_name": "Bash", "tool_input": call},
                   "gates: {ci_only: [pytest]}")
    assert done.returncode == 0, done
    (line,) = done.stderr.splitlines()
    assert "ci_only not checked" in line and "PyYAML" in line, line


def test_the_context_gate_refuses_a_subagent_it_cannot_judge(tree: Tree) -> None:
    (tree.root / "data" / "venv").mkdir(parents=True)
    at_context(tree, 190_000)
    extra = {"CLAUDE_PLUGIN_DATA": str(tree.root / "data")}
    code, out, _ = finish(hook(tree, json.dumps(event(tree)), extra=extra))
    assert code == 0
    answer = json.loads(out)
    reason = denied(answer)
    assert "cannot judge" in reason and "PyYAML is missing" in reason and FIX in reason
    assert "not enforcing" in answer["systemMessage"]  # the user sees it too


def test_the_context_gate_lets_a_role_main_session_through_loud(tree: Tree) -> None:
    """A main session under a runner's role refused on every call could never run the bootstrap."""
    (tree.root / "data" / "venv").mkdir(parents=True)
    extra = {"CLAUDE_PLUGIN_DATA": str(tree.root / "data"), "DEV_LOOP_ROLE": "builder"}
    code, out, _ = finish(hook(tree, json.dumps(event(tree, None)), extra=extra))
    assert code == 0
    assert set(json.loads(out)) == {"systemMessage"}, out


@pytest.fixture
def installed(tmp_path: Path) -> tuple[Path, Path]:
    """A plugin copy and a git project on a feature branch, where an edit is normally allowed."""
    copy = tmp_path / "plugin"
    for part in ("hooks", "bin", "src"):
        shutil.copytree(PLUGIN / part, copy / part, ignore=shutil.ignore_patterns("__pycache__"))
    root = tmp_path / "project"
    root.mkdir()
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@noreply", "-C", str(root)]
    for args in (["init", "-q", "-b", "main"], ["commit", "-q", "--allow-empty", "-m", "i"],
                 ["checkout", "-q", "-b", "feature"]):
        subprocess.run([*git, *args], check=True, capture_output=True)  # noqa: S603
    return copy, root


def branch_guard(copy: Path, root: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ | {"CLAUDE_PROJECT_DIR": str(root), "CLAUDE_PLUGIN_ROOT": str(copy)}
    payload = {"tool_name": "Write", "tool_input": {"file_path": str(root / "a.txt")}}
    return subprocess.run(["sh", str(copy / "hooks" / "branch-guard.sh")],  # noqa: S603, S607
                          input=json.dumps(payload), env=env, capture_output=True, text=True,
                          check=False, timeout=60)


def test_the_branch_guard_edits_on_a_feature_branch(installed: tuple[Path, Path]) -> None:
    assert branch_guard(*installed).returncode == 0


def test_the_branch_guard_refuses_when_no_python_has_pyyaml(installed: tuple[Path, Path]) -> None:
    copy, _ = installed
    no_python = '#!/usr/bin/env bash\necho "dl: no Python with PyYAML; run x/dl-bootstrap" >&2\n'
    (copy / "bin" / "dl").write_text(no_python + "exit 2\n", "utf-8")
    refused(branch_guard(*installed), "branch-guard")


def test_the_branch_guard_refuses_when_no_python_runs(installed: tuple[Path, Path]) -> None:
    copy, _ = installed
    (copy / "bin" / "dl").write_text("echo '{\"integration\": \"main\"}'\n", "utf-8")
    (copy / "bin" / "dl-python").write_text("echo 'dl: no Python found' >&2\nexit 127\n", "utf-8")
    done = branch_guard(*installed)
    assert done.returncode == 2, done  # noqa: PLR2004
    assert "branch-guard: " in done.stderr and FIX in done.stderr, done


def test_new_files_are_neutral() -> None:
    assert check([PLUGIN / "tests" / "test_guard_dependencies.py"]) == []
