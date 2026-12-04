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
from collections.abc import Iterator
from pathlib import Path

from .review_rules import END, START, guides

BLOCK = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)


def _at(root: Path, rev: str, path: str) -> str | None:
    shown = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=root, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", check=False)
    return shown.stdout if shown.returncode == 0 else None


def _prose(text: str) -> str:
    return " ".join(BLOCK.sub(" ", text).split())  # the block and the blank lines around it out


def source(root: Path, head: str, paths: list[str]) -> Iterator[str]:
    """Yield the paths (top-relative, changed since `head`) that count as source changes: every
    path that is no guide first, so a caller asking whether any does stops before a guide is read
    (two `git show` each)."""
    named = {guide.relative_to(root).as_posix() for guide in guides(root)}  # AGENTS.md too
    guide = [path.endswith("CLAUDE.md") or path in named for path in paths]
    yield from (path for path, is_guide in zip(paths, guide) if not is_guide)
    for path in (path for path, is_guide in zip(paths, guide) if is_guide):
        old, new = _at(root, head, path), _at(root, "HEAD", path)
        if old is not None and new is not None and START in new and _prose(old) == _prose(new):
            continue
        yield path
