"""`dl review fix-brief` formatting (v0.4.25 D4): Out of scope keeps its own heading, a wrapped
list item is joined whole, and only a finding on a source file asks for a new failing test."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_fix_brief import CRID, brief, root, section, thread  # noqa: F401 - root is a fixture

PROPOSAL = """# Proposal

## Out of scope
- the export format stays as it is today, and the import keeps
  its column order
- no new command

## Guardrails
* a refused write leaves
  the file untouched
"""


@pytest.fixture
def wrapped(root: Path) -> Path:  # noqa: F811 - the imported fixture
    (root / ".dev-loop/changes/ch1/proposal.md").write_text(PROPOSAL, encoding="utf-8")
    return root


def test_out_of_scope_has_its_own_heading(wrapped: Path, monkeypatch, capsys) -> None:
    code, out, err = brief(monkeypatch, capsys, [thread(7, "src/a.py", f"**major** x{CRID}")],
                           ["7"])
    assert code == 0, err
    scope = section(out, "Out of scope")
    assert "no new command" in scope and scope.strip() != "none"
    decisions = section(out, "Decisions")
    assert "no new command" not in decisions and "export format" not in decisions
    assert "the file untouched" in decisions  # a guardrail stays a decision


def test_a_wrapped_list_item_is_joined_whole(wrapped: Path, monkeypatch, capsys) -> None:
    code, out, err = brief(monkeypatch, capsys, [thread(7, "src/a.py", f"**major** x{CRID}")],
                           ["7"])
    assert code == 0, err
    assert ("- the export format stays as it is today, and the import keeps its column order"
            in section(out, "Out of scope"))
    assert "- a refused write leaves the file untouched" in section(out, "Decisions")


@pytest.mark.parametrize("path", ["README.md", ".dev-loop/changes/ch1/records.jsonl",
                                  ".dev-loop/changes/ch1/verify-report.md", "docs/guide.txt"])
def test_a_doc_record_or_report_finding_asks_for_the_corrected_text(
        root: Path, monkeypatch, capsys, path: str) -> None:  # noqa: F811
    threads = [thread(7, "src/a.py", f"**major** x{CRID}"), thread(8, path, f"**major** y{CRID}")]
    code, out, err = brief(monkeypatch, capsys, threads, ["7", "8"])
    assert code == 0, err
    done = section(out, "Done when")
    assert "- Thread 7: its new test fails before the fix and passes after." in done
    assert "- Thread 8: show the corrected text." in done
    assert "Thread 8: its new test" not in done
