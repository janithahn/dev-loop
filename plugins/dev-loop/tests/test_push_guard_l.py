"""v0.4.25 part L (L2): an unknown folder's refusal says why and gives the way out.

The reason names why the line is not plain and offers both ways out: push by name, or run the
`cd <wt> && git push -u origin HEAD` as its own command (DECISIONS D20).
"""

from __future__ import annotations

import json
from pathlib import Path

from test_neutral import check
from test_push_guard import denied, git, project, run  # noqa: F401 - the fixture


def test_an_unknown_folder_names_both_ways_out(project: Path) -> None:  # noqa: F811
    tree = project.parent / "wt-l2"
    git(project, "worktree", "add", "-q", "-b", "feat/wt-l2", str(tree))
    command = (f"cd {tree} && git add -A && git commit -m 'feat(x): y' "
               "&& git push -u origin HEAD")
    done = run(command, project)
    denied(done, "cannot be read")
    reason = json.loads(done.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
    assert "not plain" in reason, reason
    assert "git push -u origin <branch>" in reason, reason
    assert "cd <wt> && git push -u origin HEAD` as its own command" in reason, reason


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
