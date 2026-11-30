"""v0.4.25 part J (J1, J2): the raw `&` scan is quote-blind; `coproc` is a background start.

J1: the scan knows one quoting form, a single-quoted span that opens and closes on one line. An
`&` after an odd number of backslashes is literal; an operator pair counts only when its other
character is unescaped. Every other `&` is lone and refused headless (DECISIONS D18).
J2: `coproc` starts a background process with no `&`: refused headless like `nohup`.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_rules_guard_headless import run

LOOP = "for i in 1; do((x<<2)); done\n"
MISSES = [
    'pid="$(nohup ./srv --dir "$d" >/dev/null 2>&1 & echo $!)"',
    'echo "$(sleep 60 "x" &)"',
    'echo "`sleep 60 "x" &`"',
    LOOP + "# don't wait\nnohup ./srv >/dev/null &\necho 'started'",
    LOOP + "cat <<EOF\nit's\nEOF\nnohup ./srv >/dev/null &\necho 'started'",
    LOOP + "echo $'\\'' ; sleep 60 & echo 'x'",
    LOOP + "srv --sep=a\\>&",
    LOOP + "srv --sep=a\\&&",
    LOOP + "srv --sep=a\\|&",
]


@pytest.mark.parametrize("command", MISSES)
def test_a_background_start_part_i_missed_is_refused_headless(command: str) -> None:
    done = run(command, "sdk-cli")
    assert done.returncode == 2 and "background" in done.stderr, done


@pytest.mark.parametrize("command", [
    "curl 'http://x/?a=1&b=2' && echo ok",
    "sed 's/x/&/' f",
    "cmd 2>&1 | tee f",
    "a &> f",
    "a &>> f",
    "a |& b",
    "a && b",
    "echo a\\&b",
])
def test_an_ampersand_that_starts_nothing_passes_headless(command: str) -> None:
    done = run(command, "sdk-cli")
    assert (done.returncode, done.stderr) == (0, ""), done


# The accepted cost (DECISIONS D18): an `&` in double quotes is refused headless; the message says
# how to rewrite it. Interactive sessions are unchanged.
MOVED = [  # passed headless before part J; moved here from older tests, not weakened
    'python3 - <<"PY"\nimport os; os.system("a && b &")\nPY',
    'echo "nohup x &" && echo "setsid"',
    'echo "run & wait"',  # from test_rules_guard.py
]


@pytest.mark.parametrize("command", ['echo "a & b"', 'git commit -m "A & B"', *MOVED])
def test_an_ampersand_in_double_quotes_is_refused_headless_only(command: str) -> None:
    done = run(command, "sdk-cli")
    assert done.returncode == 2 and "a lone & at" in done.stderr, done
    assert '"and"' in done.stderr and "single quotes on one line" in done.stderr, done
    assert run(command, "cli").returncode == 0


@pytest.mark.parametrize("command", [
    "echo \"it's\" ; sleep 60 & echo 'x'",  # a ' in double quotes opens nothing
    "echo 'a\\' ; sleep 60 & echo 'b'",  # no escape inside single quotes
    "echo 'line1\nit's ; sleep 60 & echo 'x'",  # a quote left open on an earlier line
    "echo \\' ; sleep 60 & echo \\'",  # an escaped quote opens nothing
])
def test_a_single_quote_bash_does_not_read_as_one_hides_nothing(command: str) -> None:
    done = run(command, "sdk-cli")
    assert done.returncode == 2 and "background" in done.stderr, done


@pytest.mark.parametrize("command", ["coproc sleep 60", "coproc srv { ./srv; }",
                                     "true && coproc sleep 60"])
def test_coproc_is_refused_headless_only(command: str) -> None:
    done = run(command, "sdk-cli")
    assert done.returncode == 2 and "background" in done.stderr, done
    assert run(command, "cli").returncode == 0


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
