"""v0.4.25 part K (K3, K4): background starts with no `&`; case terminators; the message.

K3, headless only: a process substitution `<(` or `>(` anywhere is refused; `coproc` is a word
after or before a quote too; under `eval` or a shell's `-c`, single-quoted spans are not exempt
from the raw `&` scan. K4: `;&` and `;;&` are case terminators, not a lone `&`; the refusal says
the single-quoted form works only before any other quoting in the command (DECISIONS D19).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_rules_guard_headless import run

HIDDEN = [
    ": <(sleep 60)",
    "exec 3< <(./srv)",
    "true > >(sleep 60)",
    'eval "coproc sleep 60"',
    'bash -c "coproc sleep 60"',
    "eval 'coproc sleep 60'",
    "bash -c 'sleep 60 &'",
    "eval 'sleep 60 &'",
    "sh -c 'nohup srv &'",
    "xargs -I{} sh -c '{} &'",
    "/bin/sh -c 'sleep 60 &'",
    "diff <(a) <(b)",  # the accepted cost
]


@pytest.mark.parametrize("command", HIDDEN)
def test_a_background_start_with_no_plain_ampersand_is_refused_headless_only(
        command: str) -> None:
    done = run(command, "sdk-cli")
    assert done.returncode == 2 and "background" in done.stderr, done
    assert run(command, "cli").returncode == 0


@pytest.mark.parametrize("command", ["case x in x) a;& esac", "case x in x) a;;& esac",
                                     "curl 'a?b=1&c=2' && echo ok"])
def test_a_case_terminator_or_a_single_quoted_ampersand_passes_headless(command: str) -> None:
    done = run(command, "sdk-cli")
    assert (done.returncode, done.stderr) == (0, ""), done


def test_the_message_says_the_single_quoted_form_goes_before_other_quoting() -> None:
    done = run('git commit -m "x" && curl \'a?b=1&c=2\'', "sdk-cli")
    assert done.returncode == 2, done
    assert "before any other quoting in the command" in done.stderr, done


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
