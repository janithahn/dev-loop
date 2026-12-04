"""tools/validate.sh: strict but for the known bin/ warning (D24), driven by a fake `claude`."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "tools" / "validate.sh"
BIN = ("  ❯ bin: claude.ai refuses a plugin with files in its bin/ folder, though Claude Code loads "
       "it.")
DIRECTORY = "⚠ Found 1 plugin directory warning:\n\n  ❯ .claude-plugin/plugin.json icon: No icon\n"


def validate(tmp_path: Path, printed: str, code: int = 0) -> subprocess.CompletedProcess[str]:
    fake = tmp_path / "claude"
    (tmp_path / "out.txt").write_text(printed, encoding="utf-8")
    fake.write_text(f"#!/bin/sh\necho \"$*\" > '{tmp_path / 'args.txt'}'\n"
                    f"cat '{tmp_path / 'out.txt'}'\nexit {code}\n", encoding="utf-8")
    fake.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"}
    return subprocess.run([shutil.which("bash") or "bash", str(SCRIPT), "x"], env=env,  # noqa: S603
                          capture_output=True, text=True, check=False)


def report(*warnings: str) -> str:
    found = f"⚠ Found {len(warnings)} warning{'s' if len(warnings) > 1 else ''}:\n\n" \
        + "\n".join(warnings) + "\n\n" if warnings else ""
    return f"Validating plugin: x\n{found}Provides:\n  ❯ bin: dl\n\n{DIRECTORY}\n✔ Validation passed\n"


@pytest.mark.skipif(os.name == "nt", reason="a POSIX fake claude")
def test_the_known_bin_warning_alone_passes(tmp_path: Path) -> None:
    assert validate(tmp_path, report(BIN)).returncode == 0
    assert validate(tmp_path, report()).returncode == 0


@pytest.mark.skipif(os.name == "nt", reason="a POSIX fake claude")
def test_any_other_warning_or_a_failed_validation_fails(tmp_path: Path) -> None:
    other = "  ❯ hooks: a new rule"
    done = validate(tmp_path, report(BIN, other))
    assert done.returncode == 1 and "a new rule" in done.stdout
    assert validate(tmp_path, report(), code=1).returncode == 1


@pytest.mark.skipif(os.name == "nt", reason="a POSIX fake claude")
def test_it_runs_the_validator_without_strict(tmp_path: Path) -> None:
    """0.4.32: with --strict back in the script the known warning fails CI again (0.4.30)."""
    validate(tmp_path, report(BIN))
    assert (tmp_path / "args.txt").read_text(encoding="utf-8").split() == ["plugin", "validate", "x"]


@pytest.mark.skipif(os.name == "nt", reason="a POSIX fake claude")
def test_a_warning_it_cannot_read_fails_closed(tmp_path: Path) -> None:
    """0.4.32: a header or line format the script does not know (colour codes, a new glyph) read
    no warning, so every warning passed. The count must match the lines read."""
    printed = report(BIN).replace("  ❯ bin:", "  * bin:")
    done = validate(tmp_path, printed)
    assert done.returncode == 1 and "format not understood" in done.stdout
