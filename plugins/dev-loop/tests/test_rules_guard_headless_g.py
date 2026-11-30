"""v0.4.25 part G (G5): the headless background check reads valid bash, and catches what F6 missed.

`$((` is arithmetic only when it closes as `))`; `$((nohup srv &) )` is a subshell in a `$( )`.
`<<` inside `(( ))` is no heredoc. `<<\\WORD`, quotes nested in `$( )` inside "...", and ANSI-C
`$'...'` with `\\'` are read, not refused; a truly unreadable command is still refused headless.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_rules_guard_headless import run


@pytest.mark.parametrize("command", [
    "x=$((nohup srv &) )",  # a subshell in a command substitution: bash's fallback form
    "(( y = x<<2 ))\nnohup srv",  # `<<` in (( )): the next line is a command, not a body
    "(( y = x<<2 ))\nsleep 60 &",
    "echo $'don\\'t' & ls",
])
def test_a_background_after_arithmetic_or_ansi_c_text_is_refused(command: str) -> None:
    done = run(command, "sdk-cli")
    assert done.returncode == 2 and "background" in done.stderr, done


@pytest.mark.parametrize("command", [
    "cat <<\\EOF > f && echo ok\nit's here\nEOF\n",
    "cat <<'EOF' > f && echo ok\nit's here\nEOF\n",
    'cat <<"EOF" > f && echo ok\nit\'s here\nEOF\n',
    "cat <<-EOF > f && echo ok\n\tit's here\n\tEOF\n",
    'echo "$(echo "it\'s")" && ls',
    "echo $'don\\'t' && ls",
    "(( y = x<<2 )) && echo ok",
    "echo $(( 1 + (2*3) )) && ls",
])
def test_valid_bash_is_read_not_refused(command: str) -> None:
    done = run(command, "sdk-cli")
    assert (done.returncode, done.stderr) == (0, ""), done


def test_a_truly_unreadable_command_is_still_refused_headless() -> None:
    done = run("echo \"$(echo 'it) && ls &", "sdk-cli")
    assert done.returncode == 2 and "cannot read" in done.stderr, done


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
