"""`dl ci size-cap` against its base: what a branch cannot change about its own cap."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_ci_steps import branch, git, project  # noqa: F401 - project is the fixture

from dev_loop.ci import steps

RAISED = "version: 1\nsize: {cap: 1000, advise: 100, production: ['*.py']}\n"
Out = pytest.CaptureFixture[str]


def no_config_base(root: Path) -> str:
    git(root, "rm", "-q", "dev-loop.yaml")
    git(root, "commit", "-qm", "no config")
    return git(root, "rev-parse", "HEAD")


def test_an_adoption_pr_that_bundles_code_is_counted(project: Path, capfd: Out) -> None:  # noqa: F811
    base = no_config_base(project)
    branch(project, RAISED, {"a.py": 300})
    assert steps.main(["size-cap", "--base", base]) == 1
    out = capfd.readouterr().out
    assert f"size cap: {base} has no dev-loop.yaml; using the stricter of the working " in out
    assert "default cap: 200; globs from the working tree" in out
    assert "300 production lines is over the 200-line cap" in out


def test_a_config_only_adoption_pr_counts_nothing(project: Path, capfd: Out) -> None:  # noqa: F811
    base = no_config_base(project)
    branch(project, RAISED, {})
    assert steps.main(["size-cap", "--base", base]) == 0
    out = capfd.readouterr().out
    assert "has no dev-loop.yaml; using the stricter of the working " in out
    assert "size cap: 0 production lines (cap 200)" in out


def test_the_environment_cannot_raise_the_cap(
    project: Path, capfd: Out, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    base = git(project, "rev-parse", "HEAD")
    branch(project, RAISED, {"a.py": 60})
    monkeypatch.setenv("SIZE_CAP", "99999")
    monkeypatch.setenv("SIZE_ADVISE", "99999")
    assert steps.main(["size-cap", "--base", base]) == 1
    assert "60 production lines is over the 50-line cap" in capfd.readouterr().out


def test_a_branch_cannot_raise_only_the_advice(project: Path, capfd: Out) -> None:  # noqa: F811
    base = git(project, "rev-parse", "HEAD")
    branch(project, "version: 1\nsize: {cap: 50, advise: 50, production: ['*.py']}\n",
           {"a.py": 30})
    assert steps.main(["size-cap", "--base", base]) == 0
    assert "30 production lines; over 20, consider a split." in capfd.readouterr().out


def test_a_branch_cannot_empty_the_production_globs(project: Path, capfd: Out) -> None:  # noqa: F811
    base = git(project, "rev-parse", "HEAD")
    branch(project, "version: 1\nsize: {cap: 50, advise: 20, production: []}\n", {"a.py": 60})
    assert steps.main(["size-cap", "--base", base]) == 1
    assert "60 production lines is over the 50-line cap" in capfd.readouterr().out


def committed_base(root: Path, text: str) -> str:
    (root / "dev-loop.yaml").write_text(text, encoding="utf-8")
    git(root, "commit", "-qam", "base config")
    return git(root, "rev-parse", "HEAD")


def test_a_base_with_managers_as_a_mapping_is_read_whole(
    project: Path, capfd: Out,  # noqa: F811
) -> None:
    """v0.4.25 A1: the shape an earlier plugin wrote no longer sends size-cap to its fallback."""
    base = committed_base(project, "version: 1\n"
                          "managers: {someone: {email: noreply@example.org, kind: x}}\n"
                          "size: {cap: 50, advise: 20, production: ['*.py']}\n")
    branch(project, RAISED, {"a.py": 60})
    assert steps.main(["size-cap", "--base", base]) == 1
    out = capfd.readouterr().out
    assert f"size cap: cap, advice and globs from {base}\n" in out
    assert "60 production lines is over the 50-line cap" in out


def test_a_base_with_unknown_keys_still_lends_its_size_section(
    project: Path, capfd: Out,  # noqa: F811
) -> None:
    """v0.4.25 A2: keys another plugin version wrote are warned once and ignored."""
    base = committed_base(project, "version: 1\nfuture: {a: 1}\nreview: {later: true}\n"
                          "size: {cap: 50, advise: 20, production: ['*.py'], later: 1}\n")
    branch(project, RAISED, {"a.py": 60})
    assert steps.main(["size-cap", "--base", base]) == 1
    out, err = capfd.readouterr()
    assert f"size cap: cap, advice and globs from {base}\n" in out
    assert "60 production lines is over the 50-line cap" in out
    warned = [line for line in err.splitlines() if "does not know" in line]
    assert warned == [f"size cap: {base}'s dev-loop.yaml has keys this plugin does not know, "
                      "ignored: future, review.later, size.later"]


def test_the_working_trees_own_unknown_key_is_still_refused(
    project: Path, capfd: Out,  # noqa: F811
) -> None:
    base = git(project, "rev-parse", "HEAD")
    branch(project, "version: 1\nfuture: 1\nsize: {cap: 50, advise: 20, production: ['*.py']}\n",
           {"a.py": 10})
    assert steps.main(["size-cap", "--base", base]) == 1
    assert "config.future: unknown key" in capfd.readouterr().err


def test_an_empty_production_list_is_said_loudly(
    project: Path, capfd: Out,  # noqa: F811
) -> None:
    """v0.4.25 A3: a cap that counts nothing is never a quiet pass."""
    empty = "version: 1\nsize: {cap: 50, advise: 20, production: []}\n"
    base = committed_base(project, empty)
    branch(project, empty, {"a.py": 60})
    assert steps.main(["size-cap", "--base", base]) == 0
    out = capfd.readouterr().out
    assert ("size cap: OFF, size.production is empty so no line counts; "
            "set it in dev-loop.yaml (dl doctor shows it red)") in out


def test_a_base_with_unknown_keys_and_no_size_section_stays_refused(
    project: Path, capfd: Out,  # noqa: F811
) -> None:
    """A2's leniency lends a size section; with none, never the empty default globs."""
    base = committed_base(project, "version: 1\nfuture: {a: 1}\n")
    branch(project, RAISED, {"a.py": 300})
    assert steps.main(["size-cap", "--base", base]) == 1
    out, err = capfd.readouterr()
    assert "size cap: base config refused (" in out
    assert "300 production lines is over the 200-line cap" in out
    assert "does not know" not in err


def test_a_base_with_unknown_keys_and_a_bad_value_stays_refused(
    project: Path, capfd: Out,  # noqa: F811
) -> None:
    base = committed_base(project, "version: 1\nfuture: 1\ncaps: {enabled: 3}\n"
                          "size: {cap: 50, advise: 20, production: ['*.py']}\n")
    branch(project, RAISED, {"a.py": 60})
    assert steps.main(["size-cap", "--base", base]) == 1
    out, err = capfd.readouterr()
    assert f"size cap: size section from {base} (the rest of its config refused: " in out
    assert "does not know" not in err
