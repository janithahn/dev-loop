"""Which assertions a round's fix cut: dropped and not added back as written, with its one
version pin moved (DECISIONS D23, D25), or with its one version literal turned into one of the
project's pin references (`review.pin_references`, D26). Each kept line takes an added line of
its own."""

from __future__ import annotations

import re
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from ..config import PROJECT, load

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
# A quoted version literal a pin reference may stand in for (D26).
QUOTED = re.compile(r"\"[a-z]?\d+\"|'[a-z]?\d+'")


def masked(line: str) -> str:
    """`line` with its one version token masked (NUL: no diff text holds one): the digits of
    the token a named version or revision is compared with (D25), else its quoted "v<n>"
    (D23); with none or several, as written."""
    pinned = PINNED.search(line)
    if pinned and pinned.lastindex and len(TOKEN.findall(line)) == 1 \
            and not NEGATED.search(line):
        start, end = pinned.span(pinned.lastindex)  # the token alone: its digits, not its form
        return line[:start] + re.sub(r"\d+", "\0", line[start:end]) + line[end:]
    return PIN.sub("\0", line) if len(PIN.findall(line)) == 1 else line


SHUT = {"[": "]", "(": ")"}  # the bracket a reference opens, and the one it closes with


def shape(refs: list[str]) -> re.Pattern[str]:
    """The one allowed stand-in: at most one `module.` prefix, a named reference, one quoted
    key and the bracket the reference opened: `VERSIONS["id"]`, `pins.pinned("id")`. An
    allowed shape, not a banned list: anything else (a comment, a message, an operator, a
    chain) is no stand-in."""
    forms = [rf"{re.escape(ref)}\s*(?P<q{i}>[\"'])[\w.:/@-]+(?P=q{i})\s*"
             + re.escape(SHUT[ref[-1]]) for i, ref in enumerate(refs) if ref[-1:] in SHUT]
    if not forms:  # no reference written up to its bracket: none stands in
        return re.compile(r"(?!)")
    return re.compile(rf"(?:\w+\.)?(?:{'|'.join(forms)})")


def referenced(text: str, spare: list[str], refs: list[str]) -> str | None:
    """The spare added line that is `text` with its one quoted version literal turned into a
    pin reference (D26): the rest as written, the reference one plain expression; None."""
    found = list(QUOTED.finditer(text))
    if not refs or len(found) != 1 or NEGATED.search(text):
        return None
    prefix, suffix = text[:found[0].start()], text[found[0].end():]
    for line in spare:
        middle = line[len(prefix):len(line) - len(suffix)] if line.startswith(prefix) \
            and line.endswith(suffix) and len(line) > len(prefix) + len(suffix) else ""
        if middle and shape(refs).fullmatch(middle):
            return line
    return None


def cut(rest: list[tuple[str, str]], added: set[str], refs: list[str]) -> list[str]:
    """The assertions `rest` drops and does not add back: as written, with its one version pin
    moved, or with its literal turned into a pin reference, each taking an added line of its
    own."""
    removed = {t for sign, t in rest if sign == "-"}
    spare = [t for sign, t in rest if sign == "+" and t not in removed]
    moved = Counter(masked(t) for t in spare)
    gone = []
    for sign, text in rest:
        if sign != "-" or not CUT.search(text) or text in added:
            continue
        if moved[masked(text)]:
            moved[masked(text)] -= 1
            spare.remove(next(t for t in spare if masked(t) == masked(text)))
        elif (line := referenced(text, spare, refs)) is not None:
            spare.remove(line)
            moved[masked(line)] -= 1
        else:
            gone.append(text)
    return gone


def pin_references(root: Path, pr: Any) -> list[str]:  # noqa: ANN401 - the host's own PR id
    """`review.pin_references` (D26), read only from what the PR cannot write: the host names
    this branch's PR and its target, the remote is one `.git/config` lists, the provider is not
    `local` (its records are in the tree), and the working tree's config is the one at the fork
    from the target, byte for byte. Anything else: none, said once on stderr."""
    from .round_guard import _git  # noqa: PLC0415 - round_guard imports this module

    path = root / PROJECT
    if "pin_references" not in (path.read_text(encoding="utf-8") if path.is_file() else ""):
        return []  # nothing named: no host call, no note
    loaded = load(root)
    remote, found, asked = str(loaded.get("branches.remote")), None, ""
    branch = _git(root, "branch", "--show-current").stdout.strip()
    if loaded.get("host.provider") != "local":
        found, asked = _host_pr(pr, branch)
    why = asked or _distrust(root, loaded, found)  # the host's own reason first
    target = str((found or {}).get("targetRefName", "")).removeprefix("refs/heads/")
    ref = f"refs/remotes/{remote}/{target}"
    held = None if why else _git(root, "show", f"{ref}:./{PROJECT}")
    fork = _git(root, "merge-base", ref, "HEAD").stdout.strip() if held and not held.returncode \
        else ""
    if not why and (not held or held.returncode):
        why = f"{ref} holds no {PROJECT} here (not fetched?)"
    if why or not fork or not _config_held(root, fork):
        why = why or "the config is not the target branch's at the fork"
        print(f"dl record: note: review.pin_references not read: {why}", file=sys.stderr)
        return []
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / PROJECT).write_text(held.stdout, encoding="utf-8")
        theirs = load(Path(tmp))
    return [] if theirs.error else [str(r) for r in theirs.get("review.pin_references") or []]


def _distrust(root: Path, loaded: Any, found: dict[str, Any] | None) -> str:  # noqa: ANN401
    """Why the PR's target cannot be trusted here; "" when it can."""
    from .round_guard import _git  # noqa: PLC0415 - round_guard imports this module

    remote = str(loaded.get("branches.remote"))
    branch = _git(root, "branch", "--show-current").stdout.strip()
    if loaded.get("host.provider") == "local":
        return "the local host's PR records are in the tree"
    if remote not in _git(root, "remote").stdout.split():
        return f"remote {remote!r} is not one git lists"
    if not found or found.get("sourceRefName") != f"refs/heads/{branch}":
        return "the host did not name this branch's PR and its target"
    return ""


def _host_pr(pr: Any, branch: str) -> tuple[dict[str, Any] | None, str]:  # noqa: ANN401
    """The host's record of `pr` when it is the open PR the host holds for `branch` (never a
    closed one, another fork's, or a PR the caller names at will), and why not otherwise."""
    from ..hosts import adapter  # noqa: PLC0415 - only a named reference asks the host

    try:
        host = adapter()
        open_pr = host.pr_for_branch(branch)
        if open_pr is None or str(open_pr) != str(pr):
            return None, f"pr {pr} is not the host's open PR for {branch}"
        found: dict[str, Any] = host.pr_get(pr)
    except Exception as error:  # noqa: BLE001 - any failure to ask means no references
        return None, f"the host could not say ({type(error).__name__}: {error})"
    return found, ""


def _config_held(root: Path, since: str) -> bool:
    """True when the project config is the one at `since` byte for byte (D26): a config the
    PR changed, or one git does not track, may name a branch of its own."""
    from .round_guard import _git  # noqa: PLC0415 - round_guard imports this module

    held = _git(root, "show", f"{since}:./{PROJECT}")
    path = root / PROJECT
    now = path.read_text(encoding="utf-8") if path.is_file() else None
    return held.returncode == 0 and now == held.stdout
