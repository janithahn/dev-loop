"""The README's records table lists every kind `dl record` writes, with its file and line format,
so a host project can register them (v0.4.25 D5)."""

from __future__ import annotations

import re
from pathlib import Path

from dev_loop.records.record_grammar import GRAMMAR

README = Path(__file__).resolve().parents[3] / "README.md"


def line_format(text: str) -> str:
    """A kind's line as the table shows it: `<field>` placeholders, `|` escaped for Markdown."""
    return re.sub(r"\{(\w+)\}", r"<\1>", text).replace("|", "\\|")


def rows() -> dict[str, str]:
    """The Records section's table rows, by kind."""
    section = README.read_text(encoding="utf-8").split("\n## Records\n", 1)[1].split("\n## ")[0]
    found = {}
    for line in section.splitlines():
        if kind := re.match(r"\| `([a-z-]+)` \|", line):
            found[kind[1]] = line
    return found


def test_every_kind_the_writer_writes_is_in_the_table() -> None:
    table = rows()
    assert set(table) == set(GRAMMAR)  # no kind missing, none the writer cannot write
    for kind, (file, text) in GRAMMAR.items():
        row = table[kind]
        assert f"| {file} |" in row, kind
        if "\n" in text.strip("\n"):  # a block (the lesson): its heading line stands for it
            assert line_format(text.strip("\n").splitlines()[0]) in row, kind
        else:
            assert f"`{line_format(text)}`" in row, kind
