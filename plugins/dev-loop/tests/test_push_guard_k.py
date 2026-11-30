"""v0.4.25 part K (K2): the folder reader counts a move only on a plain line.

A `cd`/`pushd` move is known only when the whole command holds no `#`, `<<`, `(`, `)`, `{`, `}`,
backtick, `$(`, `$'`, `|` (any form) and none of the compound words (`if`, `then`, ... `function`),
and the move is joined to what follows by `&&`, its only redirection to `/dev/null` or `&N`. In
every other case a line naming `cd`, `pushd` or `popd` makes the folder unknown: a bare or HEAD
push is denied, a push naming its branch is judged by name (DECISIONS D19).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_push_guard import allowed, denied, git, project, run  # noqa: F401 - the fixture

PUSH = "git push origin HEAD"
HIDDEN = [  # each from main with {w} a feature worktree: bash still pushes main
    "true # x; cd {w}\n" + PUSH,
    "cat <<EOF\ncd {w}\nEOF\n" + PUSH,
    "cd {w} | true; " + PUSH,
    "cd {w} |& true; " + PUSH,
    "(\ncd {w}\n)\n" + PUSH,
    "x=$(\ncd {w}\n)\n" + PUSH,
    "false && cd {w}; " + PUSH,
    "true || cd {w}; " + PUSH,
    "if false; then\ncd {w}\nfi\n" + PUSH,
    "echo $'\\' ; cd {w} ; \\'' ; " + PUSH,
    "cd {w} </nonexistent; " + PUSH,
    "cd {w} 2>/nonexistent/x; " + PUSH,
    "cd(){{ :; }}; cd {w}; " + PUSH,
    "cd {w}; " + PUSH,  # plain, but not joined by && (accepted cost)
    "cd {w} </nonexistent && " + PUSH,
    "cd {w} && " + PUSH + " # done",
]


def feature_tree(project: Path) -> Path:  # noqa: F811
    tree = project.parent / "wt-k2"
    git(project, "worktree", "add", "-q", "-b", "feat/wt-k2", str(tree))
    return tree


@pytest.mark.parametrize("command", HIDDEN)
def test_a_move_off_a_plain_line_is_unknown(project: Path, command: str) -> None:  # noqa: F811
    tree = feature_tree(project)
    denied(run(command.format(w=tree), project), "cannot be read")


@pytest.mark.parametrize("command", HIDDEN[:3])
def test_a_named_branch_is_still_judged_by_name(project: Path, command: str) -> None:  # noqa: F811
    tree = feature_tree(project)
    allowed(run(command.format(w=tree).replace(PUSH, "git push origin feat/wt-k2"), project))


@pytest.mark.parametrize("move", ["cd {w} && git push origin HEAD",
                                  "cd -- {w} && git push -u origin HEAD",
                                  "cd {w} 2>/dev/null && git push origin HEAD",
                                  "cd {w} >/dev/null 2>&1 && git push origin HEAD"])
def test_a_plain_move_joined_by_and_is_judged_by_its_folder(
        project: Path, move: str) -> None:  # noqa: F811
    tree = feature_tree(project)
    allowed(run(move.format(w=tree), project))
    denied(run(move.format(w=project), project, cwd=tree), "main is protected")


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
