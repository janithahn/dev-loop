"""v0.4.24 part D: `dl propose` with an unreachable remote branches from the local integration
branch, said in one line, and a fetch that hangs is cut short (a field run hung ~2 min).
Run: python -m pytest test_propose_offline.py -q (from the plugin's tests folder).
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from dev_loop import propose
from test_neutral import check
from test_propose import git, repo  # noqa: F401 - the fixture

PLUGIN = Path(__file__).resolve().parents[1]


def offline_line(err: str) -> str:
    (line,) = err.splitlines()
    assert line.startswith("dl propose: cannot fetch origin/main") and "local main" in line, line
    return line


def test_an_unreachable_remote_branches_from_local_main(
    repo: Path, capsys: pytest.CaptureFixture[str]  # noqa: F811
) -> None:
    git(repo, "remote", "set-url", "origin", str(repo.parent / "missing.git"))
    assert propose.main(["offline"]) == 0
    out, err = capsys.readouterr()
    tree = Path(out.strip())
    assert git(tree, "branch", "--show-current") == "dev-loop/offline"
    assert git(tree, "rev-parse", "HEAD") == git(repo, "rev-parse", "main")
    offline_line(err)


def test_a_hanging_fetch_is_cut_short(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    hang = repo.parent / "hang.sh"  # a remote helper that never answers
    hang.write_text("#!/bin/sh\nsleep 30\n", "utf-8")
    hang.chmod(0o755)
    git(repo, "config", "protocol.ext.allow", "always")
    git(repo, "remote", "set-url", "origin", f"ext::{hang}")
    monkeypatch.setattr(propose, "FETCH_TIMEOUT", 1)
    started = time.monotonic()
    assert propose.main(["hung"]) == 0
    assert time.monotonic() - started < 15  # noqa: PLR2004 - never the 30 s the remote takes
    assert "timed out" in offline_line(capsys.readouterr().err)


def test_new_files_are_neutral() -> None:
    assert check([PLUGIN / "tests" / "test_propose_offline.py"]) == []
