"""v0.4.25 part A3: `dl doctor` is red when size.production is empty: the cap counts nothing."""

from __future__ import annotations

from pathlib import Path

from test_doctor import STEPS, _row, proj  # noqa: F401 - proj is the fixture
from test_neutral import check

from dev_loop import doctor

PLUGIN = Path(__file__).resolve().parents[1]


def test_an_empty_production_list_is_red(proj: Path, capsys) -> None:  # noqa: ANN001, F811
    (proj / "dev-loop.yaml").write_text("version: 1\nhost: {org: a, project: p, repo: r}\n" + STEPS)
    assert _row("size cap") == ("size cap", False, "size cap off: size.production is empty")
    assert doctor.main([]) == 1
    assert "RED  size cap         size cap off: size.production is empty" in capsys.readouterr().out
    fix = next(r for r in doctor.json_rows(proj) if r["name"] == "size cap")["fix"]
    assert fix == "set size.production in dev-loop.yaml to the globs of the hand-written code"


def test_a_production_list_is_green(proj: Path) -> None:  # noqa: F811
    assert _row("size cap") == ("size cap", True, "counts src/*")


def test_new_files_are_neutral() -> None:
    assert check([PLUGIN / "tests" / "test_doctor_size.py"]) == []
