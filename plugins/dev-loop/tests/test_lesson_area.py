"""C6a: a lesson no area guide covers is written to no guide, and `dl lesson` says so."""

from __future__ import annotations

from pathlib import Path

import pytest
from dev_loop.records import lesson
from test_lesson_rules import ARGS, logged
from test_neutral import check
from test_review_pitfalls import root  # noqa: F401 - the project fixture
from test_review_rules import AREA, CASE, FRONT, write_text

GUIDES = (AREA, FRONT, CASE)


@pytest.mark.parametrize("path", ["tests/g.py", "tests/workspace/test_x.py", "web/tests/a.test.ts",
                                  "docs/x.md"])
def test_a_lesson_no_guide_covers_writes_no_guide_and_says_so(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], path: str,
) -> None:
    logged(root, monkeypatch)
    write_text(root / path, "")
    assert lesson.main(ARGS) == 0  # an older lesson in the analysis area, its block written
    capsys.readouterr()
    before = {g: (root / g / "CLAUDE.md").read_bytes() for g in GUIDES}
    assert lesson.main([*ARGS[:6], f"Files: {path}", "Round: 1"]) == 0
    out = capsys.readouterr().out
    assert {g: (root / g / "CLAUDE.md").read_bytes() for g in GUIDES} == before, path
    assert f"no area guide covers {path}: no guide written" in out, out


def test_a_covered_path_says_nothing_of_it(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    logged(root, monkeypatch)
    assert lesson.main(ARGS) == 0
    out = capsys.readouterr().out
    assert f"wrote {AREA}/CLAUDE.md" in out and "no area guide covers" not in out


def test_files_neutral() -> None:
    assert check([Path(__file__)]) == []
