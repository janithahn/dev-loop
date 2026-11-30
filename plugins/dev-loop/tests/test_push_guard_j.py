"""v0.4.25 part J (J3): the push guard's folder reader is a strict whitelist.

The line splits into segments on `&&`, `||`, `;`, `|` and newline outside quotes. A segment moves
the folder to a known path only when it is exactly `cd <literal>` or `pushd <literal>` (optionally
`--` first, optionally trailing redirections). Any other segment naming `cd`, `pushd` or `popd`
makes the folder unknown, so a bare or HEAD push is denied (DECISIONS D18).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_push_guard import allowed, denied, git, project, run  # noqa: F401 - the fixture

PUSH = "git push origin HEAD"


def feature_tree(project: Path, name: str = "wt-j3") -> Path:  # noqa: F811
    tree = project.parent / name
    git(project, "worktree", "add", "-q", "-b", f"feat/{name.replace('~', '-')}", str(tree))
    return tree


@pytest.mark.parametrize("move", ["cd {} extra", "pushd {} extra", "(cd {} && true)"])
def test_a_move_bash_does_not_make_from_main_is_denied(
        project: Path, move: str) -> None:  # noqa: F811
    tree = feature_tree(project)
    denied(run(f"{move.format(tree)}; {PUSH}", project), "cannot be read")


@pytest.mark.parametrize("move", ["{{ cd {}; }} &&", "X=1 cd {};", ">/dev/null cd {};"])
def test_a_hidden_cd_to_main_from_a_worktree_is_denied(
        project: Path, move: str) -> None:  # noqa: F811
    tree = feature_tree(project)
    denied(run(f"{move.format(project)} {PUSH}", project, cwd=tree), "cannot be read")


@pytest.mark.parametrize("move", ["cd {}", "cd -- {}", "cd {} 2>/dev/null", "pushd {} >/dev/null"])
def test_an_exact_move_is_judged_by_its_folder(project: Path, move: str) -> None:  # noqa: F811
    tree = feature_tree(project)
    allowed(run(f"{move.format(tree)} && {PUSH}", project))
    denied(run(f"{move.format(project)} && {PUSH}", project, cwd=tree), "main is protected")


def test_a_tilde_inside_a_word_is_literal(project: Path) -> None:  # noqa: F811
    tree = feature_tree(project, "ABCDEF~1")  # a Windows short-path shape
    allowed(run(f"cd {tree} && {PUSH}", project))


def test_a_push_without_any_cd_is_judged_where_it_runs(project: Path) -> None:  # noqa: F811
    tree = feature_tree(project)
    allowed(run(f"echo cd-like && {PUSH}", project, cwd=tree))
    denied(run(PUSH, project), "main is protected")


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
