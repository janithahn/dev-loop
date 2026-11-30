"""The done rule's source scope: an area guide changed only in its do-not-repeat block is none.

`dl lesson` rewrites the generated block (`review_rules.START` to `END`) of an area guide (a
CLAUDE.md, or any file the `knowledge.guides` globs name, AGENTS.md say) on a records commit;
that is no source change, so a verify record before it stays current. A guide whose prose
changed too, or any other path, is source. A path git cannot show at both commits is source
(nothing compared is never clean).
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .review_rules import END, START, guides

BLOCK = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)


def _at(root: Path, rev: str, path: str) -> str | None:
    shown = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=root, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", check=False)
    return shown.stdout if shown.returncode == 0 else None


def _prose(text: str) -> str:
    return " ".join(BLOCK.sub(" ", text).split())  # the block and the blank lines around it out


def source(root: Path, head: str, paths: list[str]) -> list[str]:
    """Return the paths (top-relative, changed since `head`) that count as source changes."""
    found = []
    named = {guide.relative_to(root).as_posix() for guide in guides(root)}  # AGENTS.md too
    for path in paths:
        if path.endswith("CLAUDE.md") or path in named:
            old, new = _at(root, head, path), _at(root, "HEAD", path)
            if old is not None and new is not None and START in new and _prose(old) == _prose(new):
                continue
        found.append(path)
    return found
