"""v0.4.25 part I (I1): a headless run refuses a lone `&` the reader cannot place.

The background check is the reader's verdict OR a raw scan of the whole text: a lone `&` (not
`&&`, `>&`, `&>`, `<&`, `|&`) outside quotes and backslash escapes. The scan knows nothing of
heredocs, arithmetic or comments, so a reader slip never lets a background command through.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_rules_guard_headless import run


@pytest.mark.parametrize("command", [
    "x=$(( $(nproc) << 1 ))\nmake -j$x &",
    "(( y = $(echo 1) << 2 ))\nnohup srv &",
    "x=$(( `echo 1` << 2 ))\nsleep 60 &",
    "(( x = $((y+1)) << 2 ))\nnohup srv &",
    "if true; then((x<<2)); fi\nnohup srv &",
    "for i in 1; do((x<<2)); done\nnohup srv &",
])
def test_a_lone_ampersand_the_reader_misses_is_refused(command: str) -> None:
    done = run(command, "sdk-cli")
    assert done.returncode == 2 and "background check: a lone & at" in done.stderr, done


@pytest.mark.parametrize("command", [
    "curl 'http://x/?a=1&b=2' && echo ok",
    "cmd 2>&1 | tee f",
    "a &> f",
    "a && b",
    "a |& tee f",
    "a &>> f",
])
def test_ampersands_that_start_nothing_pass_headless(command: str) -> None:
    done = run(command, "sdk-cli")
    assert (done.returncode, done.stderr) == (0, ""), done


@pytest.mark.parametrize("command", [
    'echo "$(nohup srv &)"',  # a substitution inside "..." runs its command
    "(( y = $(echo 1) << 2 ))\necho it\\'s\nnohup srv &",
    "cat <<EOF\nit's\nEOF\nnohup srv &",  # an unclosed quote hides nothing
])
def test_a_lone_ampersand_behind_a_substitution_or_stray_quote_is_refused(command: str) -> None:
    done = run(command, "sdk-cli")
    assert done.returncode == 2 and "background" in done.stderr, done


# The accepted cost (DECISIONS D17): these passed headless before part I; the raw scan cannot tell
# a heredoc body, a comment or a bitwise `&` from a command, so they are refused headless now.
ACCEPTED_COST = [
    "cat > notes.md <<'EOF'\nbuild && test & done\nit's fine\nEOF\necho written",
    "cat <<-EOF > a.txt\n\tx & y\n\tEOF",
    "ls # it's & done",
    "(( y = x & 1 )) && echo $y",
]


@pytest.mark.parametrize("command", ACCEPTED_COST)
def test_the_accepted_cost_is_refused_headless_only(command: str) -> None:
    done = run(command, "sdk-cli")
    assert done.returncode == 2 and "a lone & at" in done.stderr, done
    assert run(command, "cli").returncode == 0


@pytest.mark.parametrize("command", [
    "cat > notes.md <<'EOF'\nbuild && test || done\nit's fine\nEOF\necho written",
    "ls # it's && done",
    "(( y = x && 1 )) && echo $y",
])
def test_heredoc_comment_and_arithmetic_without_a_lone_ampersand_pass(command: str) -> None:
    done = run(command, "sdk-cli")
    assert (done.returncode, done.stderr) == (0, ""), done


def test_the_raw_scan_names_the_place() -> None:
    done = run("(( y = $(echo 1) << 2 ))\nnohup srv &", "sdk-cli")
    assert "a lone & at 2:11 could not be placed" in done.stderr, done


def test_an_interactive_run_is_unchanged() -> None:
    assert run("x=$(( $(nproc) << 1 ))\nmake -j$x &", "cli").returncode == 0


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
