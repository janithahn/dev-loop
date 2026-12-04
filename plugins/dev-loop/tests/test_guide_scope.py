"""C6b: an area guide whose only change is its do-not-repeat block (`dl lesson`) is no source.

The done rule reads a verify record stale when code changed since its head; a records commit
that refreshed a guide's generated block leaves verify current, a prose edit or code does not.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from dev_loop.records import guide_scope, record
from dev_loop.records.review_rules import END, START
from test_neutral import check

GUIDE = "src/a/CLAUDE.md"


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root,
                          check=True, capture_output=True, text=True).stdout.strip()


def commit(root: Path, path: str, text: str) -> None:
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", f"edit {path}")


def guide(lesson: str, prose: str = "Intro.") -> str:
    return f"# a\n\n{prose}\n\n{START}\n## Do not repeat\n{lesson}\n{END}\n\n## Key files\n"


def verified(tmp_path: Path, first: str) -> tuple[Path, str]:
    """A project with code and a guide, verified at its first commit; its head."""
    tmp_path.mkdir(exist_ok=True)
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "dev-loop.yaml").write_text("version: 1\n", encoding="utf-8")
    commit(tmp_path, "src/a/x.py", "x = 1\n")
    commit(tmp_path, GUIDE, first)
    return tmp_path, git(tmp_path, "rev-parse", "HEAD")


def test_a_block_only_guide_change_leaves_verify_current(tmp_path: Path) -> None:
    root, head = verified(tmp_path, guide("- None in the window."))
    commit(root, GUIDE, guide("- L1: a lesson\n- L2: another"))
    commit(root, ".dev-loop/changes/c1/learnings.md", "# lessons\n")
    assert record.stale(head, root) is False


def test_a_block_first_inserted_is_no_source_either(tmp_path: Path) -> None:
    root, head = verified(tmp_path, "# a\n\nIntro.\n\n## Key files\n")
    commit(root, GUIDE, guide("- L1: a lesson"))
    assert record.stale(head, root) is False


def test_guide_prose_or_code_still_makes_verify_stale(tmp_path: Path) -> None:
    root, head = verified(tmp_path, guide("- None."))
    commit(root, GUIDE, guide("- L1: a lesson", prose="Intro, rewritten."))
    assert record.stale(head, root) is True
    root2, head2 = verified(tmp_path / "two", guide("- None."))
    commit(root2, GUIDE, guide("- L1: a lesson"))
    commit(root2, "src/a/x.py", "x = 2\n")
    assert record.stale(head2, root2) is True


def test_an_agents_md_guide_the_globs_name_is_no_source_either(tmp_path: Path) -> None:
    """0.4.25 F11: every area guide `knowledge.guides` names is exempt, not *CLAUDE.md alone."""
    agents = "src/a/AGENTS.md"
    tmp_path.mkdir(exist_ok=True)
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "dev-loop.yaml").write_text(
        "version: 1\nknowledge: {guides: ['src/*/AGENTS.md']}\n", encoding="utf-8")
    commit(tmp_path, agents, guide("- None."))
    head = git(tmp_path, "rev-parse", "HEAD")
    commit(tmp_path, agents, guide("- L1: a lesson"))
    assert record.stale(head, tmp_path) is False
    commit(tmp_path, agents, guide("- L1: a lesson", prose="Intro, rewritten."))
    assert record.stale(head, tmp_path) is True


def test_files_neutral() -> None:
    assert check([Path(__file__)]) == []


def test_a_code_change_answers_stale_without_reading_a_guide(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """0.4.31: `dl status` took minutes on a large project: stale() read every changed guide at
    both commits (two `git show` each) though one code change already answers it."""
    root, head = verified(tmp_path, guide("- None."))
    commit(root, GUIDE, guide("- L1: a lesson"))
    commit(root, "src/a/x.py", "x = 2\n")
    shown: list[str] = []
    real = guide_scope._at
    monkeypatch.setattr(guide_scope, "_at", lambda r, rev, p: shown.append(p) or real(r, rev, p))
    assert record.stale(head, root) is True
    assert shown == []
