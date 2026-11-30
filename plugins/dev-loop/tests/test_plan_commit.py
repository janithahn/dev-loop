"""C1: the plan commit takes the whole change folder, every record propose and approval wrote.

propose -> approve (the hook) -> the planner's files -> the commit commands the plan skill and the
planner agent give, run as written: nothing in the change folder is left untracked or modified.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import test_neutral  # noqa: E402
from test_e2e import approve, dl, env, git, host, reach, work  # noqa: E402, F401 - fixtures

PLUGIN = Path(__file__).resolve().parents[1]
TEXTS = ["skills/plan/SKILL.md", "agents/planner.md"]


def commands(name: str) -> list[str]:
    """The text's `git add` and `git commit` commands, in its order."""
    text = " ".join((PLUGIN / name).read_text(encoding="utf-8").split())
    return re.findall(r"`(git (?:add|commit) [^`]+)`", text)


def test_the_plan_commit_leaves_the_change_folder_clean(
    work: Path, env: dict[str, str],
) -> None:
    online = reach(env, work.parent / "origin.git")
    assert dl(work, env, "init").returncode == 0
    git(work, "config", "--unset", "core.hooksPath", env=env)  # the githooks have their own tests
    git(work, "add", "-A", env=env)
    git(work, "commit", "-qm", "dev loop", env=env)
    git(work, "push", "-q", "origin", "HEAD:main", env=online)
    proposed = dl(work, online, "propose", "add-search", "--title", "Add search")
    assert proposed.returncode == 0, proposed.stderr
    tree = Path(proposed.stdout.strip())
    folder = ".dev-loop/changes/add-search"
    approve(tree, env, "add-search")
    for planned in ("spec.md", "design.md", "tasks.md"):
        (tree / folder / planned).write_text(f"# {planned}\n", encoding="utf-8")
    run = commands(TEXTS[0])
    assert [c.split()[1] for c in run] == ["add", "commit"], run
    for line in run:
        line = line.replace("<change folder>", folder).replace("<change>", "add-search")
        done = subprocess.run(  # noqa: S602 - the skill's own command line
            line, shell=True, cwd=tree, env=env, capture_output=True, text=True, check=False)
        assert done.returncode == 0, (line, done.stderr)
    assert git(tree, "status", "--porcelain", "--", folder, env=env) == ""
    tracked = git(tree, "ls-files", "--", folder, env=env).split()
    assert f"{folder}/records.jsonl" in tracked and f"{folder}/proposal.md" in tracked
    assert git(tree, "log", "-1", "--format=%s", env=env) == "add-search: plan"


def test_the_planner_agent_gives_the_same_commands() -> None:
    assert commands(TEXTS[1]) == commands(TEXTS[0])


def test_files_neutral() -> None:
    assert test_neutral.check([Path(__file__), *(PLUGIN / t for t in TEXTS)]) == []
