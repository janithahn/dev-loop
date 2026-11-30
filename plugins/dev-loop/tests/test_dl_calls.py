"""v0.4.25 B4: skills and agents call dl by its plugin path, never a bare `dl` off PATH.

The plugin's bin folder is not on every Bash call's PATH: `dl` ran in one turn and was "command
not found" in the next. Claude Code writes the plugin's folder in place of ${CLAUDE_PLUGIN_ROOT}
when it loads a plugin skill or agent, so `"${CLAUDE_PLUGIN_ROOT}/bin/dl" <subcommand>` runs
from any folder, PATH or not. The frontmatter (a description, not a call) is not read.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
from dev_loop.__main__ import TABLE  # noqa: E402

FILES = sorted([*(PLUGIN / "skills").glob("*/SKILL.md"), *(PLUGIN / "agents").glob("*.md")])
BARE = re.compile(r"(?<![\w/.\"$-])dl [a-z<\[-]")
CALL = '"${CLAUDE_PLUGIN_ROOT}/bin/dl"'


def plain(path: Path) -> str:
    """A skill or agent's text with each dl call written `dl`: what the older text tests read."""
    return path.read_text(encoding="utf-8").replace(CALL, "dl")


def body(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return text.split("---\n", 2)[2] if text.startswith("---\n") else text


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.relative_to(PLUGIN).as_posix())
def test_no_bare_dl_call(path: Path) -> None:
    lines = [line for line in body(path).splitlines() if BARE.search(line)]
    assert lines == [], f"{path.name}: call dl as {CALL}"


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.relative_to(PLUGIN).as_posix())
def test_every_call_names_a_real_subcommand(path: Path) -> None:
    for sub in re.findall(re.escape(CALL) + r" ([a-z][a-z-]*)", body(path)):
        assert sub in TABLE, f"{path.name}: dl {sub}"


def test_the_fallback_is_documented() -> None:
    text = (PLUGIN.parents[1] / "ARCHITECTURE.md").read_text(encoding="utf-8")
    section = text.split("## Skills and agents call dl by its path")[1].split("\n## ")[0]
    assert CALL in section and "PATH" in section


def test_the_grep_finds_a_bare_call() -> None:
    assert BARE.search("Run `dl verify <change>`.")
    assert BARE.search("echo x | dl host threads --json")
    assert not BARE.search(f"Run `{CALL} verify <change>`.")
