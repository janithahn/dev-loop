"""C3: `dl verify` never calls a change green that no step covers, and says when it cannot tell."""

from __future__ import annotations

from pathlib import Path

import pytest
from dev_loop import verify
from test_neutral import check
from test_verify import changed, git, project, run


@pytest.fixture(autouse=True)
def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))


def test_an_uncovered_path_is_not_run_never_green_and_every_path_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    folder = changed(tmp_path, {"lint": "-c pass"}, {"lint": "backend/**"}, "frontend/a.ts")
    (tmp_path / "frontend" / "b.ts").write_text("x\n", encoding="utf-8")
    git(tmp_path, "add", "frontend/b.ts")
    git(tmp_path, "commit", "-qm", "more")
    code, report, records = run(folder)
    out = capsys.readouterr().out
    assert code == 1 and records[-1]["result"] == "not_run"
    assert "uncovered: frontend/a.ts" in out and "uncovered: frontend/b.ts" in out
    assert "verify: not_run" in out and "green" not in out
    assert "frontend/a.ts\nfrontend/b.ts" in report


def test_a_failed_step_stays_red_with_an_uncovered_path(tmp_path: Path) -> None:
    folder = changed(tmp_path, {"lint": "-c 'raise SystemExit(1)'"}, {"lint": "backend/**"},
                     "frontend/a.ts")
    code, _, records = run(folder)
    assert code == 1 and records[-1]["result"] == "red"


def test_a_covered_path_is_green_and_says_nothing_of_coverage(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    folder = changed(tmp_path, {"web": "-c pass"}, {"web": "frontend/**"}, "frontend/a.ts")
    code, _, records = run(folder)
    out = capsys.readouterr().out
    assert code == 0 and records[-1]["result"] == "green"
    assert "uncovered" not in out and "unchecked" not in out


def test_empty_covers_prints_one_loud_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    folder = project(tmp_path, {"unit": "-c pass"})
    code, _, records = run(folder)
    out = capsys.readouterr().out
    loud = [line for line in out.splitlines() if "coverage unchecked" in line]
    assert code == 0 and records[-1]["result"] == "green"
    assert loud == [verify.UNCHECKED], out
    assert verify.UNCHECKED.startswith("WARNING verify: coverage unchecked: verify.covers is empty")


def test_files_neutral() -> None:
    assert check([Path(__file__)]) == []
