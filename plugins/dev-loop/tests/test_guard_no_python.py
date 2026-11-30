"""v0.4.24 part E (M1): a law guard whose Python does not run never lets the call through.

Claude Code treats a hook's exit other than 0 or 2 as a non-blocking error, so a launcher that
exits 127 (or a Store `python3` alias that exits 9009) let the brief contract, the rules guard and
the context gate pass every call unchecked. Here each guard runs its own hooks.json command on a
PATH with no Python, or with only a `python3` that exits 9009, and answers as DECISIONS.md D3 says:
the branch guard and the brief contract refuse; the rules guard refuses a call naming a guarded
file and lets any other through loud; the context gate refuses a subagent's call and lets a main
session's through loud.
Run: python -m pytest test_guard_no_python.py -q (from the plugin's tests folder).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from test_neutral import check

PLUGIN = Path(__file__).resolve().parents[1]
TOOLS = ("bash", "sh", "cat", "head", "grep", "sed", "dirname", "git", "mktemp", "rm", "tr",
         "env", "printf")
STORE_ALIAS = "#!/bin/sh\necho 'Python was not found; run without arguments to install' >&2\n"


def command(script: str) -> str:
    events = json.loads((PLUGIN / "hooks" / "hooks.json").read_text("utf-8"))["hooks"]
    (found,) = [hook["command"] for group in events["PreToolUse"] for hook in group["hooks"]
                if f"/hooks/{script}" in hook["command"]]
    return found


@pytest.fixture(params=["none", "store-alias"])
def fakebin(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    """A PATH of the shell tools alone; with `store-alias`, a python3 that exits 9009."""
    where = tmp_path / "fakebin"
    where.mkdir()
    for tool in TOOLS:
        found = shutil.which(tool)
        if found:
            (where / tool).symlink_to(found)
    if request.param == "store-alias":
        (where / "python3").write_text(STORE_ALIAS + "exit 9009\n", "utf-8")
        (where / "python3").chmod(0o755)
    return where


def guard(fakebin: Path, script: str, event: dict[str, object]) -> subprocess.CompletedProcess[str]:
    root = fakebin.parent / "project"
    root.mkdir(exist_ok=True)
    env = {"PATH": str(fakebin), "HOME": str(fakebin.parent / "home"),
           "CLAUDE_PLUGIN_ROOT": str(PLUGIN), "CLAUDE_PROJECT_DIR": str(root),
           "CLAUDE_PLUGIN_DATA": str(fakebin.parent / "data")}
    return subprocess.run([str(fakebin / "bash"), "-c", command(script)],
                          input=json.dumps(event | {"cwd": str(root)}), env=env,
                          capture_output=True, text=True, check=False, timeout=60)


def refused(done: subprocess.CompletedProcess[str], name: str) -> None:
    assert done.returncode == 2, done
    (line,) = done.stderr.splitlines()
    assert line.startswith(f"{name}: ") and "dl doctor" in line, line


def open_loud(done: subprocess.CompletedProcess[str], name: str) -> None:
    assert done.returncode == 0, done
    (line,) = done.stderr.splitlines()
    assert line.startswith(f"{name}: ") and "not enforcing" in line and "dl doctor" in line, line
    assert "not enforcing" in json.loads(done.stdout)["systemMessage"], done


AGENT = {"tool_name": "Agent", "tool_input": {"prompt": "## Goal\nx\n", "subagent_type": "b"}}


def test_the_brief_contract_refuses(fakebin: Path) -> None:
    refused(guard(fakebin, "brief-contract.py", AGENT), "brief-contract")


def test_the_rules_guard_refuses_a_call_naming_a_guarded_file(fakebin: Path) -> None:
    record = fakebin.parent / "project" / ".dev-loop" / "changes" / "c" / "records.jsonl"
    edit = {"tool_name": "Edit", "tool_input": {"file_path": str(record)}}
    refused(guard(fakebin, "rules-guard.py", edit), "rules-guard")
    write = {"tool_name": "Bash", "tool_input": {"command": "echo x > a/proposal.md"}}
    refused(guard(fakebin, "rules-guard.py", write), "rules-guard")


def test_the_rules_guard_lets_any_other_call_through_loud(fakebin: Path) -> None:
    done = guard(fakebin, "rules-guard.py", {"tool_name": "Bash", "tool_input": {"command": "ls"}})
    open_loud(done, "rules-guard")


def test_the_context_gate_refuses_a_subagents_call(fakebin: Path) -> None:
    event = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "agent_id": "a1b2",
             "agent_type": "dev-loop:builder"}
    refused(guard(fakebin, "context-gate.py", event), "context-gate")


def test_the_context_gate_lets_a_main_sessions_call_through_loud(fakebin: Path) -> None:
    done = guard(fakebin, "context-gate.py", {"tool_name": "Bash", "tool_input": {"command": "ls"}})
    open_loud(done, "context-gate")


def test_the_branch_guard_refuses(fakebin: Path) -> None:
    root = fakebin.parent / "project"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "feature", str(root)], check=True)
    env = {"PATH": str(fakebin), "HOME": str(fakebin.parent / "home"),
           "CLAUDE_PLUGIN_ROOT": str(PLUGIN), "CLAUDE_PROJECT_DIR": str(root),
           "CLAUDE_PLUGIN_DATA": str(fakebin.parent / "data")}
    payload = {"tool_name": "Write", "tool_input": {"file_path": str(root / "a.txt")}}
    done = subprocess.run([str(fakebin / "sh"), str(PLUGIN / "hooks" / "branch-guard.sh")],
                          input=json.dumps(payload), env=env, capture_output=True, text=True,
                          check=False, timeout=60)
    assert done.returncode == 2 and "branch-guard: " in done.stderr, done
    assert "dl doctor" in done.stderr, done


def test_a_python_that_runs_is_proven_before_it_is_used(tmp_path: Path) -> None:
    """A python3 that exits non-zero is passed over for the next candidate that runs."""
    alias = tmp_path / "py3"
    alias.write_text(STORE_ALIAS + "exit 9009\n", "utf-8")
    alias.chmod(0o755)
    works = tmp_path / "bin" / "python"
    works.parent.mkdir()
    works.write_text('#!/bin/sh\necho ran "$@"\n', "utf-8")
    works.chmod(0o755)
    env = os.environ | {"DL_PYTHON": str(alias), "CLAUDE_PLUGIN_DATA": str(tmp_path / "data"),
                        "PATH": f"{works.parent}{os.pathsep}{os.environ['PATH']}"}
    done = subprocess.run(["bash", str(PLUGIN / "bin" / "dl-python"), "hook.py"],
                          env=env, capture_output=True, text=True, check=False, timeout=30)
    assert (done.returncode, done.stdout) == (0, "ran hook.py\n"), done


def test_every_guard_command_names_its_guard() -> None:
    for script in ("brief-contract.py", "rules-guard.py", "context-gate.py"):
        name = script.removesuffix(".py")
        gate = re.escape('sh "${CLAUDE_PLUGIN_ROOT}/bin/dl-hook" ')  # 0.4.25: through the gate
        assert re.match(rf"DL_GUARD={name} {gate}bash ", command(script)), command(script)


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
