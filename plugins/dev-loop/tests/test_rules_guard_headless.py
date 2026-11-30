"""v0.4.25 B2: the background rule holds only in a headless run, and judges the command's words.

A headless run is `claude -p` (or the Agent SDK): Claude Code sets CLAUDE_CODE_ENTRYPOINT to
sdk-cli, sdk-ts or sdk-py; a dev-loop worker sets DEV_LOOP_ROLE. An interactive session (cli, an
IDE), even in bypassPermissions mode, is never refused. Heredoc bodies and quoted strings are text,
not commands: an `&&` or `&` there is never a background command.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
HOOK = PLUGIN / "hooks" / "rules-guard.py"
HEREDOC = "cat > notes.md <<'EOF'\nbuild && test & done\nit's fine\nEOF\necho written"


def run(command: str, entry: str | None, **extra: object) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items()
           if k not in {"DEV_LOOP_ROLE", "CLAUDE_CODE_ENTRYPOINT"}}
    if entry:
        env["CLAUDE_CODE_ENTRYPOINT"] = entry
    event = {"tool_name": "Bash", "permission_mode": "bypassPermissions",
             "tool_input": {"command": command, **extra}}
    return subprocess.run(  # noqa: S603 - this interpreter and our own hook
        [sys.executable, str(HOOK)], input=json.dumps(event), env=env,
        capture_output=True, text=True, check=False, timeout=30,
    )


@pytest.mark.parametrize("entry", ["sdk-cli", "sdk-ts", "sdk-py"])
def test_a_trailing_ampersand_in_a_headless_run_is_refused(entry: str) -> None:
    done = run("make build &", entry)
    assert done.returncode == 2 and "background" in done.stderr, done
    assert run("sleep 9", entry, run_in_background=True).returncode == 2


@pytest.mark.parametrize("entry", ["cli", "claude-vscode", None])
def test_the_same_in_an_interactive_run_passes(entry: str | None) -> None:
    assert run("make build &", entry).returncode == 0
    assert run("sleep 9", entry, run_in_background=True).returncode == 0


@pytest.mark.parametrize("command", [
    "git commit -m 'fix: a & b'",  # two cases moved to the J tests (D18)
])
def test_text_that_is_not_a_command_word_passes_headless(command: str) -> None:
    done = run(command, "sdk-cli")
    assert (done.returncode, done.stderr) == (0, ""), done


@pytest.mark.parametrize("command", [
    "cat > a <<EOF\nbody\nEOF\nmake &",
    "cat <<<'here' && nohup make",
    "echo 'quoted' & ",
])
def test_a_real_background_after_text_is_still_refused(command: str) -> None:
    assert run(command, "sdk-cli").returncode == 2


@pytest.mark.parametrize("command", [
    "nohup ./server & # it's the dev server",  # 0.4.25 F5: an apostrophe in a comment
    "x=$((1<<4))\nsleep 60 &",  # F6: `<<` in arithmetic is no heredoc
    "echo hi # a note\nsleep 60 &",
])
def test_a_background_beside_a_comment_or_arithmetic_is_refused_headless(command: str) -> None:
    done = run(command, "sdk-cli")
    assert done.returncode == 2 and "background" in done.stderr, done


@pytest.mark.parametrize("command", ["x=$((1<<4)) && echo $x", "echo $# ok"])
def test_comments_and_arithmetic_are_words_not_background(command: str) -> None:
    done = run(command, "sdk-cli")
    assert (done.returncode, done.stderr) == (0, ""), done


def test_a_command_the_parser_cannot_read_is_refused_headless_only() -> None:
    done = run("echo 'unclosed & sleep", "sdk-cli")
    assert done.returncode == 2, done
    (line,) = done.stderr.splitlines()
    assert "cannot read" in line and "background" in line, line
    assert run("echo 'unclosed & sleep", "cli").returncode == 0  # interactive: unchanged
    assert run("nohup ./server & # it's the dev server", "cli").returncode == 0
