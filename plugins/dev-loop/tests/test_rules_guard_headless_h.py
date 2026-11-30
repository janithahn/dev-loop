"""v0.4.25 part H (H3): arithmetic that holds a command substitution is read as commands.

bash runs a `$( )` or a backtick inside `(( ))` / `$(( ))`, so that span is not collapsed to one
word. A `((` right after `while`, `if`, `for` or `until` is arithmetic too: its `<<` is no heredoc.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_rules_guard_headless import run


@pytest.mark.parametrize("command", [
    "(( n = $(nohup srv & echo 1) ))",
    "x=$(( $(sleep 60 & echo 1) + 1 ))",
    "x=$(( `sleep 60 & echo 1` + 1 ))",
    "while((x<<2))\ndo\nnohup srv &\ndone",
])
def test_a_background_inside_or_after_arithmetic_is_refused(command: str) -> None:
    done = run(command, "sdk-cli")
    assert done.returncode == 2 and "background" in done.stderr, done


@pytest.mark.parametrize("command", [
    "(( y = x<<2 )) && echo ok",
    "x=$(( $(wc -l < f) + 1 )) && echo ok",
    "if((x<<2)); then echo ok; fi",
])
def test_arithmetic_without_a_background_is_allowed(command: str) -> None:
    done = run(command, "sdk-cli")
    assert (done.returncode, done.stderr) == (0, ""), done


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
