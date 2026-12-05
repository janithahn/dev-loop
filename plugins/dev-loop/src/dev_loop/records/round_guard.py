"""`dl record` guards on the local host: a round or lesson needs a clean `review-run` behind it,
a round's fix keeps the integration branch's assertions and tests what it changes, and the
lessons-logged count is the number of lesson records."""

from __future__ import annotations

import functools
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from ..config import PROJECT, load, project_root

SHA = re.compile(r"[0-9a-f]{7,40}")
CUT = re.compile(r"assert|expect\(")
# A quoted version literal ("v10"): an assertion that pins a check's version moves with it.
PIN = re.compile(r"([\"'])v\d+\1")
# A version token: a quoted letter-and-digits literal ("h18") or a bare integer (81). D25.
TOKEN = re.compile(r"\"[a-z]?\d+\"|'[a-z]?\d+'|(?<![\w.])-?\d+(?![\w.])")
# A named version or revision (`HEADLINE_VERSION`, `params.revision`) compared with a token.
NAME = r"(?i:\b(?:\w*_)?(?:version|revision))\b"
# Equality only (`==`, `is`, `toBe`): a bound or `!=` pins no version and could go vacuous.
PINNED = re.compile(rf"{NAME}\s*(?:==|is)\s*({TOKEN.pattern})"
                    rf"|{NAME}\)\.toBe\(\s*({TOKEN.pattern})")
# A line that may negate (`not`, `!`, `False`, `assertFalse`, `toBeFalsy`) may hold `!=` spelled
# otherwise: nothing moves. Blunt on purpose: a word like `note` refuses too, never weakens.
NEGATED = re.compile(r"(?i:not|fals)|!")  # fals: false, falsy
Records = list[dict[str, Any]]


def _refuse(why: str) -> None:
    print(f"dl record: refused: {why}", file=sys.stderr)
    raise SystemExit(2)


def _lessons_counted(root: Any, loaded: Any, change: str, asked: dict[str, Any]) -> None:  # noqa: ANN401
    """Exit 2 unless `count` is the number of the change's lesson records."""
    from . import record  # noqa: PLC0415 - record imports this module
    folder = root / str(loaded.get("paths.changes")) / change
    have = sum(1 for r in record.read(folder) if r["kind"] == "lesson")
    if str(asked.get("count")) != str(have):
        _refuse(f"count={asked.get('count')} but {have} lesson records")


def _pause_cited(root: Any, loaded: Any, folder: Path, asked: dict[str, Any]) -> None:  # noqa: ANN401
    """Exit 2 unless a pause copies 20+ characters of the proposal's or a governance file's words."""
    paths = [folder / "proposal.md"]
    paths += [p for g in loaded.get("review.governance") or [] for p in sorted(root.glob(g))]
    held = " ".join(" ".join(p.read_text(encoding="utf-8").split()) for p in paths if p.is_file())
    cites = " ".join(str(asked.get("cites") or "").split())
    if len(cites) < 20 or cites not in held:
        _refuse("pause: no such words in proposal.md or a governance file. A case the approved "
                "proposal does not answer is the loop's to decide: return it under `fix needed` "
                "with the answer to build")


def _active_paused(folder: Path, change: str, asked: dict[str, Any]) -> None:
    """Exit 2 when a round's `active` is above the PR's distinct paused threads."""
    from . import record  # noqa: PLC0415 - record imports this module
    paused = {r["thread"] for r in record.read(folder)
              if r["kind"] == "pause" and r["pr"] == asked.get("pr")}
    if isinstance(asked.get("active"), int) and asked["active"] > len(paused):
        _refuse(f"active={asked['active']} but {len(paused)} paused: a thread stays active only "
                f"behind `dl record {change} pause`")


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603, S607 - git, with a checked hex anchor
        ["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8",
        errors="replace", check=False)


def _diff(root: Path, spec: list[str], *revs: str) -> list[tuple[str, str]] | None:
    """Each (sign, stripped line) the diff of `revs` adds or drops; None: git cannot."""
    done = _git(root, "diff", "--no-renames", "-U0", *revs, "--", *spec)
    if done.returncode != 0:
        return None
    return [(x[0], x[1:].strip()) for x in done.stdout.splitlines()
            if x[:1] in ("+", "-") and x[:3] not in ("+++", "---")]


def _fix_base(root: Path, loaded: Any, anchor: str) -> str:  # noqa: ANN401
    """What the fix is judged against: `anchor` with the integration point the PR has merged since
    merged into it by git (merge-tree), so a merge of the integration branch is never read as the
    fix, while a cut in a conflict's resolution, a commit or the working tree still is. A file
    the two merge with a conflict is judged against `anchor`'s own copy (so a resolution's cut
    shows), every other file against the merge. `anchor` itself when nothing was merged since,
    the integration branch already holds the fix (a merged PR, a trunk push), git cannot merge or
    write the tree, or there is no integration ref (git before 2.38 has no merge-tree
    --write-tree: the same fallback)."""
    ref = f"{loaded.get('branches.remote')}/{loaded.get('branches.integration')}"
    point = _git(root, "merge-base", ref, "HEAD")
    if point.returncode != 0 or not point.stdout.strip():
        return anchor
    merged = point.stdout.strip()
    if (_git(root, "merge-base", "--is-ancestor", merged, anchor).returncode == 0
            or _git(root, "merge-base", "--is-ancestor", anchor, merged).returncode == 0):
        return anchor  # nothing merged since, or the integration branch holds the fix itself
    top = Path(_git(root, "rev-parse", "--show-toplevel").stdout.strip() or root)
    top = top if top.is_dir() else root  # a Cygwin git names /cygdrive/...: not a folder here
    # at the top: merge-tree names paths from the working folder, --index-info from the top
    tree = subprocess.run(  # noqa: S603, S607 - git, with checked hex ids
        ["git", "merge-tree", "--write-tree", "-z", anchor, merged], cwd=top,
        capture_output=True, check=False)
    parts = tree.stdout.split(b"\0")
    head = parts[0].decode("ascii", "replace")
    if tree.returncode not in (0, 1) or not SHA.fullmatch(head):
        return anchor
    if tree.returncode == 0:
        return head
    entries = parts[1:parts.index(b"", 1)] if b"" in parts[1:] else []
    return _as_anchor_holds(top, head, entries) or anchor


def _as_anchor_holds(top: Path, tree: str, entries: list[bytes]) -> str | None:
    """`tree` with each conflicted path as the base holds it: merge-tree's stage-2 entry (the
    base's side, following a rename), absent where it has none. Written through a scratch index,
    paths on stdin as bytes; None when there is nothing to restore or git cannot."""
    removed, ours = [], []
    for entry in entries:
        info, tab, path = entry.partition(b"\t")
        fields = info.split(b" ")
        if not tab or len(fields) != 3:  # noqa: PLR2004 - mode, object, stage
            return None
        removed.append(b"0 " + b"0" * 40 + b"\t" + path)
        if fields[2] == b"2":
            ours.append(fields[0] + b" " + fields[1] + b"\t" + path)
    if not removed:
        return None
    stdin = b"".join(line + b"\0" for line in [*dict.fromkeys(removed), *ours])
    with tempfile.TemporaryDirectory() as scratch:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(scratch) / "index")}
        steps = [(["read-tree", tree], None), (["update-index", "-z", "--index-info"], stdin),
                 (["write-tree"], None)]
        done = [subprocess.run(  # noqa: S603, S607 - git, a scratch index
            ["git", *args], cwd=top, env=env, input=data, capture_output=True, check=False)
            for args, data in steps]
    out = done[-1].stdout.decode("ascii", "replace").strip()
    return out if all(d.returncode == 0 for d in done) and SHA.fullmatch(out) else None


def _origin(root: Path, loaded: Any, first: str | None, anchor: str) -> str | None:  # noqa: ANN401
    """What the PR started from: its first reviewed head, else its merge-base with integration."""
    if first:
        return first if SHA.fullmatch(first) else None
    ref = f"{loaded.get('branches.remote')}/{loaded.get('branches.integration')}"
    base = _git(root, "merge-base", ref, anchor)
    return base.stdout.strip() if base.returncode == 0 else None


def _own(root: Path, origin: str | None, anchor: str, spec: list[str]) -> set[str]:
    """The lines the fix rounds added before `anchor`; none when `origin` is unknown (strict)."""
    since = _diff(root, spec, origin, anchor) if origin else None
    return {text for sign, text in since or [] if sign == "+"}


def _masked(line: str) -> str:
    """`line` with its one version token masked (NUL: no diff text holds one): the digits of
    the token a named version or revision is compared with (D25), else its quoted "v<n>"
    (D23); with none or several, as written."""
    pinned = PINNED.search(line)
    if pinned and pinned.lastindex and len(TOKEN.findall(line)) == 1 \
            and not NEGATED.search(line):
        start, end = pinned.span(pinned.lastindex)  # the token alone: its digits, not its form
        return line[:start] + re.sub(r"\d+", "\0", line[start:end]) + line[end:]
    return PIN.sub("\0", line) if len(PIN.findall(line)) == 1 else line


def _cut(rest: list[tuple[str, str]], added: set[str]) -> list[str]:
    """The assertions `rest` drops and does not add back: as written, or with its one version
    literal moved (D23), each such move taking an added line of its own."""
    removed = {t for sign, t in rest if sign == "-"}
    moved = Counter(_masked(t) for sign, t in rest if sign == "+" and t not in removed)
    gone = []
    for sign, text in rest:
        if sign != "-" or not CUT.search(text) or text in added:
            continue
        if moved[_masked(text)]:
            moved[_masked(text)] -= 1
            continue
        gone.append(text)
    return gone


def _fix_tested(
    root: Path, loaded: Any, asked: dict[str, Any], heads: tuple[str | None, str]  # noqa: ANN401
) -> None:
    """Exit 2 when the fix since `heads[1]` cut an assertion, or changed source, no test added.

    `heads` is the PR's first reviewed head (None: no review-run record) and the round's anchor.
    No review-run record: round 1's anchor is the review's base; only the source-fix check runs.
    """
    first, anchor = heads
    # ponytail: word checks on the diff. They catch a cut assertion and a source fix with nothing
    # test-like added, never a weak test; `dl ci fix-proves` proves a test.
    globs = list(loaded.get("size.production") or [])
    spec = [".", f":(exclude){loaded.get('paths.changes')}", ":(exclude)*.md",
            *(f":(exclude,glob){g}" for g in globs)]
    base = _fix_base(root, loaded, anchor)
    rest = _diff(root, spec, base)
    src = _diff(root, [f":(glob){g}" for g in globs], base) if globs else []
    if rest is None or src is None:
        print(f"dl record: note: cannot read the fix since {anchor[:12]}; its tests were not "
              "checked", file=sys.stderr)
        return
    added = {text for sign, text in rest if sign == "+"}
    gone = _cut(rest, added)
    gone = [] if first is None and asked.get("round") == 1 else gone
    origin = _origin(root, loaded, first, anchor) if gone else None
    if gone and (gone := [t for t in gone if t not in _own(root, origin, anchor, spec)]):
        _refuse(f"the fix cut an assertion ({gone[0][:60]}): an assertion the PR had when first "
                "reviewed, or on the integration branch, is only added to; restore it, or leave "
                "the thread active and report the loop paused")
    tested = added or any("test" in t.lower() for sign, t in src if sign == "+")
    if asked.get("fixed") and src and not tested:
        _refuse(f"fixed={asked['fixed']}: source changed since {anchor[:12]} and no test was "
                "added: each fixed blocker or major has a test that pins it")


def _reviewed(root: Path, loaded: Any, change: str, asked: dict[str, Any]) -> list[dict[str, Any]]:  # noqa: ANN401
    """The local host's review-runs behind a round (its PR's) or a lesson (the change's).

    Exit 2 when there is none or the last is not clean. Another host, or the subagent
    fallback, has no such record: [].
    """
    if loaded.get("host.provider") != "local" or loaded.get("review.fallback") == "subagent":
        return []
    from ..hosts import local  # noqa: PLC0415 - only the local host has review-run records
    folder = root / str(loaded.get("paths.changes")) / change
    runs = [r for r in local.records(folder)
            if r.get("kind") == "review-run" and asked.get("pr") in (None, r.get("pr"))]
    if not runs or runs[-1].get("rc") != 0:
        _refuse(f"no clean review-run for {asked.get('pr')}" if asked["kind"] == "round" else
                f"no clean review-run on {change}: a lesson is one fixed review finding; a build "
                "note goes in the change's design.md")
    return runs


def checked(change: str, asked: dict[str, Any]) -> dict[str, Any]:
    """Return `asked`, or exit 2: no clean review-run behind a round or lesson, an untested fix."""
    root = project_root()
    loaded = load(root)
    if asked.get("kind") == "lessons-logged":
        _lessons_counted(root, loaded, change, asked)
    folder = root / str(loaded.get("paths.changes")) / change
    if asked.get("kind") == "pause":
        _pause_cited(root, loaded, folder, asked)
    if asked.get("kind") == "round" and loaded.get("host.provider") == "local":
        _active_paused(folder, change, asked)
    if asked.get("kind") not in ("round", "lesson"):
        return asked
    runs = _reviewed(root, loaded, change, asked)
    anchor = str(runs[-1]["head"] if runs else asked.get("base"))
    if asked["kind"] == "round" and SHA.fullmatch(anchor):
        _fix_tested(root, loaded, asked, (str(runs[0]["head"]) if runs else None, anchor))
    return asked


def fast_track(root: Path) -> bool:
    """`review.fast_track` from the integration branch's config (a PR cannot relax its own done
    rule), else the working tree's, as the size cap; read once until the config file or the
    integration branch's head changes."""
    path = root / PROJECT
    stamp = path.stat().st_mtime_ns if path.exists() else 0
    head = _git(root, "rev-parse", "--verify", "-q", _ref(root, stamp)).stdout.strip()
    return _fast_track(root, stamp, head)


@functools.lru_cache(maxsize=8)
def _ref(root: Path, _stamp: int) -> str:
    loaded = load(root)
    return f"{loaded.get('branches.remote')}/{loaded.get('branches.integration')}"


@functools.lru_cache(maxsize=8)
def _fast_track(root: Path, _stamp: int, _head: str) -> bool:
    loaded = load(root)
    ref = f"{loaded.get('branches.remote')}/{loaded.get('branches.integration')}"
    held = _git(root, "show", f"{ref}:./{PROJECT}")
    if held.returncode == 0:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / PROJECT).write_text(held.stdout, encoding="utf-8")
            theirs = load(Path(tmp))
        loaded = loaded if theirs.error else theirs
    return loaded.get("review.fast_track") is True


def review_gaps(rounds: Records, tasks: Records, debt: Records | None = None) -> list[str]:
    """The done rule's review gaps: a clean last round per part's PR, a reviewed PR per part.
    `debt` (fast track, no recheck): each blocker and major fixed or debt of its severity."""
    parts = len({t["part"] for t in tasks if "part" in t and t["status"] != "todo"}) or 1
    # ponytail: PRs are counted, not matched to parts; a part's PR raised twice counts twice
    prs = list(dict.fromkeys(r["pr"] for r in reversed(rounds)))[:parts]
    dirty = False
    for pr in prs:
        own = [r for r in rounds if r["pr"] == pr]
        carried = own[-2]["active"] if len(own) > 1 else 0  # this round rechecked those fixes
        last = own[-1]
        held = list({r["thread"]: r.get("severity") for r in debt or [] if r["pr"] == pr}.values())
        covered = last["fixed"] + sum(min(last[s], held.count(s)) for s in ("blocker", "major"))
        owed = last["blocker"] + last["major"] - (covered if debt is not None else 0)
        dirty |= bool(owed > 0 or last["active"] or debt is None and last["fixed"] > carried)
    gaps = ["a clean last review round"] if dirty else []
    short = f"a reviewed PR for each started part ({parts} started, {len(prs)} reviewed)"
    return gaps + ([short] if len(prs) < parts else [])
