"""v0.4.24 part D: Git Bash on Windows has no `flock`. `dl land` locks in Python (msvcrt there,
fcntl elsewhere), so doctor's tools row says the binary's absence on Windows as a note naming
that fallback, never red; elsewhere a missing flock stays red (the machine worker needs it).
Run: python -m pytest test_doctor_lock.py -q (from the plugin's tests folder).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from dev_loop import doctor, land
from test_neutral import check

PLUGIN = Path(__file__).resolve().parents[1]


def no_flock(monkeypatch: pytest.MonkeyPatch, platform: str) -> tuple[str, bool, str]:
    monkeypatch.setattr(doctor.sys, "platform", platform)
    monkeypatch.setattr(doctor.shutil, "which", lambda tool: None if tool == "flock" else "/x")
    return doctor._tools_row()  # noqa: SLF001 - the row under test


def test_windows_without_flock_is_a_note_naming_the_python_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    name, ok, detail = no_flock(monkeypatch, "win32")
    assert (name, ok) == ("tools", True), detail
    assert "flock" in detail and "msvcrt" in detail and "dl land" in detail


def test_linux_without_flock_stays_red(monkeypatch: pytest.MonkeyPatch) -> None:
    assert no_flock(monkeypatch, "linux")[1] is False


def test_the_python_lock_holds_without_the_binary(tmp_path: Path,
                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    """The fallback the note names: a second holder is refused, with no flock on PATH."""
    monkeypatch.setenv("PATH", str(tmp_path))
    held = land._lock(tmp_path / "land.lock")  # noqa: SLF001 - the lock under test
    try:
        with pytest.raises(land.Stop, match="another lander"):
            land._lock(tmp_path / "land.lock")  # noqa: SLF001
    finally:
        held.close()


def test_new_files_are_neutral() -> None:
    assert check([PLUGIN / "tests" / "test_doctor_lock.py"]) == []
