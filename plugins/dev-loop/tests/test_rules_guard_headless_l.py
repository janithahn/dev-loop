"""v0.4.25 part L (L3): `eval` is a command word, never a path segment; `-ce` is `-c`.

`eval` counts only at the start or after whitespace, `;`, `&`, `|` or `(`, and before whitespace
or the end; a `c` anywhere in a shell's single-dash option cluster counts as `-c` (DECISIONS D20).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_rules_guard_headless import run


@pytest.mark.parametrize("command", ["pytest tests/eval/test_x.py -k 'a&b'",
                                     "cat docs/changes/eval/x.md | grep 'R&D'"])
def test_eval_as_a_path_segment_does_not_lift_the_quote_exemption(command: str) -> None:
    done = run(command, "sdk-cli")
    assert (done.returncode, done.stderr) == (0, ""), done


@pytest.mark.parametrize("command", ["eval 'sleep 60 &'", "bash -ce 'sleep 60 &'",
                                     "sh -ec 'x &'", "true; eval 'x &'"])
def test_eval_or_a_shell_c_cluster_is_refused_headless(command: str) -> None:
    done = run(command, "sdk-cli")
    assert done.returncode == 2 and "background" in done.stderr, done


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
