"""v0.4.25 part H (H4): `pushd -n` changes only the stack, so the push stays where it was.

`pushd` with an option other than `--` is no move; `pushd +N` / `-N` rotates the stack, so the
folder is unknown. A plain `pushd <dir>` still moves the push to that folder.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_push_guard import allowed, denied, git, project, run  # noqa: F401 - the fixture


def feature_tree(project: Path) -> Path:  # noqa: F811
    tree = project.parent / "wt-h4"
    git(project, "worktree", "add", "-q", "-b", "feat/h4", str(tree))
    return tree


def test_pushd_n_does_not_move_the_push(project: Path) -> None:  # noqa: F811
    tree = feature_tree(project)
    denied(run(f"pushd -n {tree} && git push origin HEAD", project), "main is protected")


def test_a_plain_pushd_still_moves_the_push(project: Path) -> None:  # noqa: F811
    tree = feature_tree(project)
    allowed(run(f"pushd {tree} && git push origin HEAD", project))
    allowed(run(f"pushd -- {tree} && git push origin HEAD", project))


@pytest.mark.parametrize("rotate", ["+1", "-0"])
def test_a_stack_rotation_makes_the_folder_unknown(
        project: Path, rotate: str) -> None:  # noqa: F811
    tree = feature_tree(project)
    denied(run(f"pushd {project} && pushd {rotate} && git push", project, cwd=tree),
           "cannot be read")


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
