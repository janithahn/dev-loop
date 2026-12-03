"""bin/dl.cmd: `dl` from PowerShell and cmd on Windows, the same entry point as bin/dl.

Static checks, so they hold on a Linux CI that has no cmd.exe.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

BIN = Path(__file__).resolve().parents[1] / "bin"
CMD = BIN / "dl.cmd"


def lines() -> list[str]:
    return CMD.read_bytes().decode("ascii").split("\r\n")


def test_dl_cmd_exists_with_crlf_endings() -> None:
    raw = CMD.read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n") > 0
    attr = subprocess.run(["git", "check-attr", "eol", "--", str(CMD)], cwd=BIN,
                          capture_output=True, text=True, check=True).stdout
    assert attr.strip().endswith("eol: crlf")


def test_dl_cmd_runs_the_same_entry_point_as_dl() -> None:
    sh = (BIN / "dl").read_text("utf-8")
    text = CMD.read_bytes().decode("ascii")
    # bin/dl hands its source in as DL_SRC (v0.4.26); dl.cmd still uses -m: one module
    assert 'run_module("dev_loop", run_name="__main__", alter_sys=True)' in sh
    assert 'DL_SRC="$root/src" exec' in sh
    assert "-m dev_loop %*" in text
    assert '"$root/src"' in sh and "%root%\\src" in text
    assert "plugins/data/dev-loop-dev-loop" in sh
    assert "plugins\\data\\dev-loop-dev-loop" in text
    assert "%venv%\\.ready" in text and "%venv%\\Scripts\\python.exe" in text


def test_dl_cmd_passes_every_argument_and_keeps_the_exit_code() -> None:
    body = [line for line in lines() if line and not line.lower().startswith("rem ")]
    runs = [line for line in body if "dev_loop" in line]
    assert runs and all(line.rstrip().endswith("%*") for line in runs)
    assert sum("exit /b %errorlevel%" in line for line in body) == len(runs)


def test_dl_cmd_has_no_bracketed_block() -> None:
    """A path such as `Program Files (x86)` expanded inside ( ... ) ends the block early."""
    body = [line for line in lines() if not line.lower().startswith("rem ")]
    assert not any(re.search(r"\(\s*$|^\s*\)", line) for line in body)
    assert not any(" (" in line.split('"')[0] for line in body if line.startswith("if "))


def test_dl_cmd_never_starts_a_bare_bash_before_the_venv() -> None:
    """Part E (M2): on a default Git for Windows, `bash` is WSL's or none: say the fix instead."""
    body = [line for line in lines() if line and not line.lower().startswith("rem ")]
    assert not [line for line in body if re.match(r"\s*(bash|sh)(\.exe)?\s", line, re.IGNORECASE)]
    said = [line for line in body if line.startswith(">&2 echo ")]
    assert len(said) == 1 and "not built" in said[0] and "dl-bootstrap" in said[0], said
    after = body[body.index(said[0]) + 1]
    assert after == "exit /b 1", after
