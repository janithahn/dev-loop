"""C5: `dl init` pins LF on the change records' .md and .jsonl files in .gitattributes.

A project's own .gitattributes is merged into (its lines and bytes kept), never overwritten; a
second run changes nothing; git applies the rule to a change file.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from dev_loop import init
from test_neutral import check

RULES = [".dev-loop/changes/**/*.md text eol=lf", ".dev-loop/changes/**/*.jsonl text eol=lf"]


def run(root: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True)
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    run(tmp_path, "init", "-q")
    return tmp_path


def test_a_new_gitattributes_holds_the_rules_and_git_applies_them(repo: Path) -> None:
    assert ".gitattributes" in init.init(repo)
    assert (repo / ".gitattributes").read_text(encoding="utf-8").splitlines() == RULES
    said = run(repo, "check-attr", "eol", "--", ".dev-loop/changes/c1/tasks.md",
               ".dev-loop/changes/c1/records.jsonl", "src/app.py")
    assert said.splitlines() == [".dev-loop/changes/c1/tasks.md: eol: lf",
                                 ".dev-loop/changes/c1/records.jsonl: eol: lf",
                                 "src/app.py: eol: unspecified"]
    assert ".gitattributes" not in init.init(repo)


def test_an_existing_gitattributes_is_merged_never_overwritten(repo: Path) -> None:
    own = b"*.png binary\r\n" + RULES[0].encode() + b"\r\n"
    (repo / ".gitattributes").write_bytes(own)
    assert ".gitattributes" in init.init(repo)
    text = (repo / ".gitattributes").read_bytes()
    assert text.startswith(own)
    assert text[len(own):] == b"\n" + RULES[1].encode() + b"\n"
    assert ".gitattributes" not in init.init(repo)


def test_files_neutral() -> None:
    assert check([Path(__file__)]) == []
