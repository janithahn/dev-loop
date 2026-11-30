"""dl tasklist set <change> <id> blocked <reason>: the reason is stored, parsed and shown."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).parent)]

import test_neutral  # noqa: E402
from dev_loop import status, tasklist  # noqa: E402

BODY = "# Tasks: x\n\n### T1: First\n- Status: doing\n- Files: a.py\nbrief\n"


@pytest.fixture
def tasks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
    folder = tmp_path / ".dev-loop" / "changes" / "c1"
    folder.mkdir(parents=True)
    (folder / "tasks.md").write_text(BODY, encoding="utf-8")
    return folder / "tasks.md"


def test_blocked_takes_a_reason_stored_parsed_and_shown(
    tasks: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    assert tasklist.main(["set", "c1", "T1", "blocked", "the", "api", "is", "down"]) == 0
    text = tasks.read_text(encoding="utf-8")
    assert "- Status: blocked\n- Blocked: the api is down\n" in text
    assert tasklist.main(["parse", "c1"]) == 0
    task = json.loads(capsys.readouterr().out)[0]
    assert task["status"] == "blocked" and task["blocked"] == "the api is down"
    assert "blocked: T1 (the api is down)" in status.line(tasks.parent)


def test_a_new_status_drops_the_old_reason(tasks: Path) -> None:
    assert tasklist.main(["set", "c1", "T1", "blocked", "waiting"]) == 0
    assert tasklist.main(["set", "c1", "T1", "blocked", "still waiting"]) == 0
    assert tasks.read_text(encoding="utf-8").count("- Blocked:") == 1
    assert tasklist.main(["set", "c1", "T1", "todo"]) == 0
    assert tasks.read_text(encoding="utf-8") == BODY.replace("doing", "todo")


def test_a_reason_on_another_status_is_refused(
    tasks: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    assert tasklist.main(["set", "c1", "T1", "todo", "because"]) == 2
    assert "a reason is only for blocked" in capsys.readouterr().err
    assert tasks.read_text(encoding="utf-8") == BODY


def test_a_status_on_the_last_line_with_no_newline_gets_its_own_line() -> None:
    """0.4.25 F11: `- Status: blocked- Blocked: ...` was written when no newline ended the file."""
    text = tasklist.set_status("### T1: First\n- Status: doing", "T1", "blocked", "api down")
    assert text == "### T1: First\n- Status: blocked\n- Blocked: api down\n"
    assert tasklist.set_status("### T1: First\n- Status: doing", "T1", "done") == \
        "### T1: First\n- Status: done"  # no reason: the file's ending kept as it was


def test_files_neutral() -> None:
    assert test_neutral.check([Path(__file__)]) == []
