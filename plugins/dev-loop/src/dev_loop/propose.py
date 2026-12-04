"""`dl propose <slug> [--title T] [--resume]`: a change folder and a worktree on its own branch.

`<branches.remote>/<branches.integration>` is fetched first. Then the worktree is created, on
`branches.change_prefix<slug>` from that ref, so the change folder is written on the change's
own branch. A fetch that fails or runs past FETCH_TIMEOUT (an unreachable host) branches from the
local integration branch instead, said in one line; with no local one either, exit 1.
Prints the worktree path. Already on that branch: the folder is written in place, no fetch,
no worktree, and the root is printed. An existing branch is refused unless `--resume`: then the
worktree on it is used, or one added on it, and its folder continued.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from .config import project_root, required

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
PLUGIN = Path(os.environ.get("CLAUDE_PLUGIN_ROOT") or Path(__file__).resolve().parents[2])
FETCH_TIMEOUT = 20  # seconds; a host that does not answer by then is treated as offline


def fill(text: str, values: dict[str, str]) -> str:
    return re.sub(r"\{\{(\w+)\}\}", lambda found: values.get(found[1], ""), text)


def write_folder(folder: Path, slug: str, title: str) -> None:
    today = date.today().isoformat()
    values = {"title": title, "change_name": slug, "date": today, "updated": today,
              "problem": "", "solution": "", "questions": ""}
    folder.mkdir(parents=True)
    for name in ("proposal.md", "status.md"):
        template = (PLUGIN / "templates" / "change" / name).read_text(encoding="utf-8")
        (folder / name).write_text(fill(template, values), encoding="utf-8", newline="\n")
    (folder / "records.jsonl").touch()


def fetch(root: Path, remote: str, integration: str) -> None:
    """Fetch the integration branch; ValueError with git's last line, or the timeout.

    stderr goes to a file, not a pipe: an ssh child that outlives a killed git would hold a
    pipe open and the wait with it. No prompt for a credential: nobody may be there to answer.
    """
    env = os.environ | {"GIT_TERMINAL_PROMPT": "0"}
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as err:
        try:
            done = subprocess.run(["git", "fetch", remote, integration], cwd=root, env=env,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=err, check=False, timeout=FETCH_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise ValueError(f"timed out after {FETCH_TIMEOUT} s") from None
        err.seek(0)
        lines = err.read().strip().splitlines()
    if done.returncode:
        raise ValueError(lines[-1] if lines else "git failed")


def main_tree(root: Path) -> Path:
    """`root` as the main checkout holds it: a change worktree's own worktrees sit beside the
    main checkout, never under `<that worktree>-wt/`. `root` itself when git cannot say."""
    top = git_lines(root, "rev-parse", "--show-toplevel")
    first = git_lines(root, "worktree", "list", "--porcelain")[:1]
    if not top or not first:
        return root
    try:
        inside = root.resolve().relative_to(Path(top[0]).resolve())
    except ValueError:
        return root
    return Path(first[0].removeprefix("worktree ")) / inside


def worktree(root: Path, branch: str, base: str | None, slug: str) -> Path:
    """Add a worktree on a new branch from base, or on the existing branch when base is None.

    The existing branch is added with --force: its only entry is a prunable one (see `held`).
    """
    home = main_tree(root)
    path = home.parent / f"{home.name}-wt" / slug
    start = ["-b", branch, str(path), base] if base else ["--force", str(path), branch]
    done = subprocess.run(["git", "worktree", "add", *start], cwd=root,
                          capture_output=True, text=True, check=False)
    if done.returncode:
        error = done.stderr.strip().splitlines()[-1] if done.stderr else "git failed"
        raise ValueError(f"{branch} cannot be made: {error}")
    return path


def git_lines(root: Path, *args: str) -> list[str]:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    return done.stdout.splitlines()


def held(root: Path, branch: str) -> Path | None:
    """The worktree checked out on branch, if any; a `prunable` entry (folder not seen) is none.

    Never pruned here: an entry not seen now may be a live checkout on an unmounted drive.
    """
    listing = "\n".join(git_lines(root, "worktree", "list", "--porcelain"))
    for entry in listing.split("\n\n"):
        lines = entry.splitlines()
        if f"branch refs/heads/{branch}" in lines and not any(
                x.startswith("prunable") for x in lines):
            return Path(lines[0].removeprefix("worktree "))
    return None


def change_tree(root: Path, branch: str, branches: dict[str, str], slug: str) -> Path:
    """The worktree on an existing branch (found or added), else a new branch fetched first."""
    if git_lines(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"):
        return held(root, branch) or worktree(root, branch, None, slug)
    remote, integration = branches["remote"], branches["integration"]
    try:
        fetch(root, remote, integration)
    except ValueError as error:
        if not git_lines(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{integration}"):
            raise ValueError(f"cannot fetch {remote}/{integration}: {error}") from None
        print(f"dl propose: cannot fetch {remote}/{integration} ({error}); branching from local "
              f"{integration}", file=sys.stderr)
        return worktree(root, branch, integration, slug)
    return worktree(root, branch, f"{remote}/{integration}", slug)


def checkouts(folder: str, names: list[str]) -> list[str]:
    """The entries of `folder` that are a checkout (a worktree, a clone): never carried."""
    return [n for n in names if (Path(folder, n) / ".git").exists()]


def carry(root: Path, tree: Path) -> list[str]:
    """Copy the files kept local in root (skip-worktree, info/exclude) into the new worktree."""
    skipped = [x[2:] for x in git_lines(root, "ls-files", "-v") if x.startswith("S ")]
    exclude = Path(root, git_lines(root, "rev-parse", "--git-path", "info/exclude")[0])
    excluded = git_lines(root, "ls-files", "-o", "-i", "--directory",
                         f"--exclude-from={exclude}") if exclude.is_file() else []
    carried = []
    for name in [*skipped, *excluded]:
        source, target = root / name, tree / name
        if not source.exists() or (source / ".git").exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True, ignore=checkouts)
        else:
            shutil.copy2(source, target)
        carried.append(name)
    if skipped:
        subprocess.run(["git", "update-index", "--skip-worktree", *skipped], cwd=tree,
                       capture_output=True, check=False)
    return carried


def main(argv: list[str]) -> int:
    title = argv[argv.index("--title") + 1] if "--title" in argv[:-1] else None
    slug = argv[0] if argv and not argv[0].startswith("--") else ""
    if not SLUG.match(slug):
        print("dl propose: give a slug of a-z, 0-9 and '-'", file=sys.stderr)
        return 2
    root = project_root()
    values = required(root).values
    branch = values["branches"]["change_prefix"] + slug
    current = subprocess.run(["git", "branch", "--show-current"], cwd=root,
                             capture_output=True, text=True, check=False).stdout.strip()
    if current == branch:
        folder = root / values["paths"]["changes"] / slug
        if folder.exists():
            print(f"dl propose: {values['paths']['changes']}/{slug} exists; nothing written",
                  file=sys.stderr)
            return 1
        write_folder(folder, slug, title or slug)
        print(root)
        return 0
    if "--resume" not in argv and git_lines(root, "rev-parse", "--verify", "--quiet",
                                            f"refs/heads/{branch}"):
        tree = held(root, branch)
        where = f"worktree {tree}" if tree else "no worktree"
        print(f"dl propose: {branch} already exists ({where}); dl propose {slug} --resume "
              "continues it", file=sys.stderr)
        return 1
    try:
        path = change_tree(root, branch, values["branches"], slug)
    except ValueError as error:
        print(f"dl propose: {error}", file=sys.stderr)
        return 1
    folder = path / values["paths"]["changes"] / slug
    if folder.exists():
        print(f"dl propose: continues an existing change: {values['paths']['changes']}/{slug}",
              file=sys.stderr)
    else:
        write_folder(folder, slug, title or slug)
    if carried := carry(root, path):
        print(f"dl propose: carried local files: {', '.join(carried)}", file=sys.stderr)
    print(path)
    return 0
