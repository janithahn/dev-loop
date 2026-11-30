"""v0.4.24 part D: every hook runs the plugin venv's Python, on posix and on Windows (Git Bash).

A Windows field run had the hooks' bare `python3` resolve to an interpreter with no PyYAML, and the
venv never built (a 60 s cap on `python -m venv`), so the guards failed open. Here: bin/dl-python
picks the venv's interpreter per platform (emulated: a fake `venv/Scripts/python.exe`), says in one
line when there is none, hooks.json names no bare python3, the bootstrap caps venv creation at
600 s, not 60, and leaves
a `venv.failed` marker that `dl doctor` and the self-test read.
Run: python -m pytest test_windows_python.py -q (from the plugin's tests folder).
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from dev_loop import doctor_hooks
from test_neutral import check

PLUGIN = Path(__file__).resolve().parents[1]
LAUNCHER = PLUGIN / "bin" / "dl-python"
SAYS = "#!/bin/sh\necho {name} \"$@\"\n"


def fake(path: Path, name: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SAYS.format(name=name), "utf-8")
    path.chmod(0o755)
    return path


def launch(data: Path, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    every = os.environ | {"CLAUDE_PLUGIN_DATA": str(data), "CLAUDE_PLUGIN_ROOT": str(PLUGIN)}
    return subprocess.run(["bash", str(LAUNCHER), *args], env=every | env,  # noqa: S603, S607
                          capture_output=True, text=True, check=False, timeout=30)


@pytest.mark.parametrize(("where", "name"), [("bin/python", "posix"),
                                             ("Scripts/python.exe", "windows")])
def test_the_ready_venvs_own_interpreter_runs(tmp_path: Path, where: str, name: str) -> None:
    fake(tmp_path / "venv" / where, name)
    (tmp_path / "venv" / ".ready").touch()
    done = launch(tmp_path, "-S", "hook.py", DL_PYTHON=str(fake(tmp_path / "py3", "bare")))
    assert (done.returncode, done.stdout, done.stderr) == (0, f"{name} -S hook.py\n", ""), done


def test_no_ready_venv_is_said_in_one_line_and_a_python_still_runs(tmp_path: Path) -> None:
    fake(tmp_path / "venv" / "bin" / "python", "half-made")  # no .ready: never used
    done = launch(tmp_path, "hook.py", DL_PYTHON=str(fake(tmp_path / "py3", "bare")))
    assert done.stdout == "bare hook.py\n", done
    (line,) = done.stderr.splitlines()
    assert "not built" in line and "dl-bootstrap" in line, line


def test_a_failed_build_is_named_by_the_launcher(tmp_path: Path) -> None:
    (tmp_path / "venv.failed").write_text("python -m venv failed; see venv.log\n", "utf-8")
    done = launch(tmp_path, "hook.py", DL_PYTHON=str(fake(tmp_path / "py3", "bare")))
    (line,) = done.stderr.splitlines()
    assert "failed to build" in line and "python -m venv failed" in line, line
    assert "dl doctor" in line


def commands() -> list[str]:
    events = json.loads((PLUGIN / "hooks" / "hooks.json").read_text("utf-8"))["hooks"]
    return [hook["command"] for groups in events.values() for group in groups
            for hook in group["hooks"]]


def test_no_hook_runs_a_bare_python3() -> None:
    every = commands()
    assert every and not [c for c in every if re.search(r"(^|[;&|]\s*)python3?\b", c)], every
    python = [c for c in every if ".py\"" in c]
    assert python and all('"${CLAUDE_PLUGIN_ROOT}/bin/dl-python"' in c for c in python), python
    assert "python3" not in (PLUGIN / "hooks" / "branch-guard.sh").read_text("utf-8")
    assert "python3 -S" not in (PLUGIN / "hooks" / "self-test.py").read_text("utf-8")


def test_the_bootstrap_has_time_to_build_the_venv() -> None:
    """Claude Code kills a hook after 60 s unless it names a timeout; ensurepip can take longer."""
    events = json.loads((PLUGIN / "hooks" / "hooks.json").read_text("utf-8"))["hooks"]
    (boot,) = [hook for group in events["SessionStart"] for hook in group["hooks"]
               if "dl-bootstrap" in hook["command"]]
    assert boot.get("timeout", 60) >= 600, boot  # noqa: PLR2004
    script = (PLUGIN / "bin" / "dl-bootstrap").read_text("utf-8")
    assert "timeout 60 python3 -m venv" not in script
    assert 'cap="${DL_BOOTSTRAP_TIMEOUT:-600}"' in script
    assert 'timeout "$cap" python3 -m venv' in script


FAILING_PYTHON3 = """#!/bin/sh
# a python3 whose venv module fails, as a Windows ensurepip that never finishes would
case "$1" in -c) echo 3.99 ;; -m) echo "ensurepip: Error: pip did not install" >&2; exit 1 ;; esac
"""
WORKING_PYTHON3 = """#!/bin/sh
case "$1" in
  -c) echo 3.99 ;;
  -m) if [ "$2" = venv ]; then mkdir -p "$3/bin" && cp "$0" "$3/bin/python"; fi ;;
esac
"""


def boot(tmp_path: Path, python3: str) -> subprocess.CompletedProcess[str]:
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "python3").write_text(python3, "utf-8")
    (bin_dir / "python3").chmod(0o755)
    (bin_dir / "uv").write_text("#!/bin/sh\nexit 1\n", "utf-8")
    (bin_dir / "uv").chmod(0o755)
    env = os.environ | {"CLAUDE_PLUGIN_DATA": str(tmp_path / "data"),
                        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    return subprocess.run(["bash", str(PLUGIN / "bin" / "dl-bootstrap")],  # noqa: S603, S607
                          env=env, capture_output=True, text=True, check=False, timeout=60)


def test_a_failed_build_leaves_a_marker_and_a_good_one_clears_it(tmp_path: Path) -> None:
    done = boot(tmp_path, FAILING_PYTHON3)
    marker = tmp_path / "data" / "venv.failed"
    assert done.returncode == 1 and marker.is_file(), done
    assert "building" in done.stderr  # progress said before the slow step
    reason = marker.read_text("utf-8")
    assert len(reason.splitlines()) == 1 and "venv.log" in reason, reason
    assert "pip did not install" in (tmp_path / "data" / "venv.log").read_text("utf-8")
    done = boot(tmp_path, WORKING_PYTHON3)
    assert done.returncode == 0 and not marker.exists(), done
    assert (tmp_path / "data" / "venv" / ".ready").is_file()


def test_doctor_names_a_failed_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    (tmp_path / "venv.failed").write_text("uv venv failed; see /x/venv.log\n", "utf-8")
    name, ok, detail = doctor_hooks.environment_row()
    assert (name, ok) == ("plugin environment", False) and "uv venv failed" in detail
    (tmp_path / "venv.failed").unlink()
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / ".ready").touch()
    assert doctor_hooks.environment_row()[1] is True


def self_test_module(monkeypatch: pytest.MonkeyPatch, platform: str) -> object:
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.delenv("DEV_LOOP_SELF_TEST_TIMEOUT", raising=False)
    spec = importlib.util.spec_from_file_location("self_test", PLUGIN / "hooks" / "self-test.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_self_test_says_a_failed_build(tmp_path: Path,
                                           monkeypatch: pytest.MonkeyPatch) -> None:
    module = self_test_module(monkeypatch, sys.platform)
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    assert module.build_failed() is None  # type: ignore[attr-defined]
    (tmp_path / "venv.failed").write_text("python -m venv failed; see venv.log\n", "utf-8")
    assert "python -m venv failed" in module.build_failed()  # type: ignore[attr-defined]


def test_the_self_test_budget_is_longer_on_windows_and_still_bounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert self_test_module(monkeypatch, "linux").TIMEOUT == 5  # type: ignore[attr-defined]
    windows = self_test_module(monkeypatch, "win32").TIMEOUT  # type: ignore[attr-defined]
    assert 5 < windows <= 30  # noqa: PLR2004 - a slow process start, never an unbounded wait


def test_new_files_are_neutral() -> None:
    files = ["bin/dl-python", "bin/dl-bootstrap", "tests/test_windows_python.py"]
    assert check([PLUGIN / name for name in files]) == []
