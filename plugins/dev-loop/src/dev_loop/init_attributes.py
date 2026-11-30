"""`dl init`'s .gitattributes rules: the change records' .md and .jsonl files are stored with LF.

On Windows an editor and git's autocrlf gave plan files mixed CRLF and LF endings. The rules name
`<paths.changes>/**/*.md` and `*.jsonl`; a missing .gitattributes is created with them, an existing
one is given only the rule lines it lacks, its own bytes kept (never overwritten).
"""

from __future__ import annotations

from pathlib import Path

from .config import load

NAME = ".gitattributes"


def line_endings(root: Path) -> bool:
    """Write the LF rules into the project's .gitattributes; True when it changed."""
    from .init import add_line, write_new  # noqa: PLC0415 - init imports this module

    changes = str(load(root).get("paths.changes")).strip("/")
    rules = [f"{changes}/**/*.{kind} text eol=lf" for kind in ("md", "jsonl")]
    path = root / NAME
    if not path.exists():
        return write_new(path, "\n".join(rules) + "\n")
    return bool([rule for rule in rules if add_line(path, rule, rule)])  # every rule, no short cut
