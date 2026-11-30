"""v0.4.25 part I (I2): a `cd`/`pushd` moves the push only to a literal folder.

A word moves to a known folder only when it is a literal path (no `$`, backtick, `~`, glob, leading
`-` or `+`), optionally after `--`. `pushd -n <path>` is no move. Every other form (`-`, `+N`,
another option, no folder, `popd`) makes the folder unknown, so a bare or HEAD push is denied.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_push_guard import allowed, denied, git, project, run  # noqa: F401 - the fixture


def feature_tree(project: Path) -> Path:  # noqa: F811
    tree = project.parent / "wt-i2"
    git(project, "worktree", "add", "-q", "-b", "feat/i2", str(tree))
    return tree


@pytest.mark.parametrize("back", ["pushd -", "cd -"])
def test_a_move_back_makes_the_folder_unknown(project: Path, back: str) -> None:  # noqa: F811
    tree = feature_tree(project)
    command = f"cd {project} && cd {tree} && {back} && git push origin HEAD"
    denied(run(command, project), "cannot be read")


@pytest.mark.parametrize("move", ["pushd {}", "pushd -- {}", "cd {} 2>/dev/null"])
def test_a_literal_folder_is_judged_by_its_worktree(
        project: Path, move: str) -> None:  # noqa: F811
    tree = feature_tree(project)
    allowed(run(f"{move.format(tree)} && git push origin HEAD", project))


def test_pushd_n_is_no_move(project: Path) -> None:  # noqa: F811
    tree = feature_tree(project)
    denied(run(f"pushd -n {tree} && git push origin HEAD", project), "main is protected")


@pytest.mark.parametrize("move", ["cd -P {}", "cd -L {}", "pushd ~", "cd {}*", "cd"])
def test_any_other_form_makes_the_folder_unknown(
        project: Path, move: str) -> None:  # noqa: F811
    tree = feature_tree(project)
    denied(run(f"{move.format(tree)} && git push origin HEAD", project), "cannot be read")


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
