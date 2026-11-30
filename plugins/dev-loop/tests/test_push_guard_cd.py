"""v0.4.25 F1: a `cd` the push guard cannot read never opens the protected-branch gate.

A `cd "$(git rev-parse --show-toplevel)"`, `cd $WT` or `cd -` names a folder the guard cannot
resolve; it used to hand that text to `git -C`, read no branch, and let a bare push of protected
main through. Now the folder is unknown and a bare or HEAD push there is denied, saying why. A
literal `cd <worktree>` is still judged by that worktree's HEAD.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_push_guard import allowed, denied, git, project, run  # noqa: F401 - the fixture

UNREADABLE = ['cd "$(git rev-parse --show-toplevel)" && git push',
              "cd $WT && git push origin HEAD",
              "cd - && git push",
              "cd `git rev-parse --show-toplevel` && git push",
              "cd $WT && cd sub && git push"]


@pytest.mark.parametrize("command", UNREADABLE)
def test_a_push_after_an_unreadable_cd_on_protected_main_is_denied(
        project: Path, command: str) -> None:  # noqa: F811
    denied(run(command, project), "cannot be read")


def test_an_explicit_feature_destination_after_an_unreadable_cd_is_judged(
        project: Path) -> None:  # noqa: F811
    allowed(run("cd $WT && git push origin feat/x", project))
    denied(run("cd $WT && git push origin main", project), "main is protected")


def test_a_literal_cd_to_a_worktree_judges_its_head(project: Path) -> None:  # noqa: F811
    tree = project.parent / "wt-f1"
    git(project, "worktree", "add", "-q", "-b", "feat/f1", str(tree))
    allowed(run(f"cd {tree} && git push", project))
    allowed(run(f"cd $WT && cd {tree} && git push origin HEAD", project))  # absolute: known again
    denied(run(f"cd {project} && git push", project), "main is protected")


# --- v0.4.25 G4: a redirect is not the folder; pushd / builtin cd are cd, popd is unknown ---


def feature_tree(project: Path) -> Path:
    tree = project.parent / "wt-g4"
    git(project, "worktree", "add", "-q", "-b", "feat/g4", str(tree))
    return tree


def test_a_cd_with_a_redirect_is_judged_by_its_folder(project: Path) -> None:  # noqa: F811
    tree = feature_tree(project)
    allowed(run(f"cd {tree} 2>/dev/null && git push -u origin HEAD", project))
    allowed(run(f"cd {tree} >/dev/null 2>&1 && git push", project))
    denied(run(f"cd {project} 2>/dev/null && git push", project, cwd=tree), "main is protected")


@pytest.mark.parametrize("verb", ["pushd", "builtin cd", "cd --"])  # cd -P: unknown since I2
def test_pushd_and_builtin_cd_move_the_push(project: Path, verb: str) -> None:  # noqa: F811
    tree = feature_tree(project)
    denied(run(f"{verb} {project} && git push", project, cwd=tree), "main is protected")


def test_popd_makes_the_folder_unknown(project: Path) -> None:  # noqa: F811
    tree = feature_tree(project)
    denied(run(f"pushd {project} && popd && git push", project, cwd=tree), "cannot be read")


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
