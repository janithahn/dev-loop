"""v0.4.27: `dl` prints UTF-8 whatever the stream's own encoding.

On Windows a redirected stdout is cp1252, so `dl review context` failed with UnicodeEncodeError on
a guide holding "≤", and the review round stopped before it ran. Here the stream is forced to
cp1252 (PYTHONIOENCODING), as Windows sets it, on any host.
Run: python -m pytest test_utf8_output.py -q (from the plugin's tests folder).
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path

import pytest
from dev_loop import __main__ as main

PLUGIN = Path(__file__).resolve().parents[1]


def test_review_context_prints_a_guide_holding_non_cp1252_text(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "dev-loop.yaml").write_text("version: 1\n", "utf-8")
    (tmp_path / "CLAUDE.md").write_text("A file at most 300 lines (≤ 400) → split it.\n", "utf-8")
    drop = ("CLAUDE_PLUGIN_ROOT", "CLAUDE_PROJECT_DIR")
    env = {k: v for k, v in os.environ.items() if k not in drop}
    env |= {"DL_PYTHON": sys.executable, "CLAUDE_PLUGIN_DATA": str(tmp_path / "data"),
            "PYTHONIOENCODING": "cp1252"}
    done = subprocess.run(["bash", str(PLUGIN / "bin" / "dl"), "review", "context", "CLAUDE.md"],
                          cwd=tmp_path, env=env, capture_output=True, check=False, timeout=60)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    assert "≤ 400) → split" in done.stdout.decode("utf-8")


def test_both_streams_turn_utf8_and_keep_their_error_handlers(
        monkeypatch: pytest.MonkeyPatch) -> None:
    out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="surrogateescape")
    err = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="backslashreplace")
    monkeypatch.setattr(main.sys, "stdout", out)
    monkeypatch.setattr(main.sys, "stderr", err)
    main.utf8_output()
    assert (out.encoding, out.errors) == ("utf-8", "surrogateescape")
    assert (err.encoding, err.errors) == ("utf-8", "backslashreplace")


def test_a_stream_without_reconfigure_is_left_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main.sys, "stdout", io.StringIO())
    main.utf8_output()  # no AttributeError
