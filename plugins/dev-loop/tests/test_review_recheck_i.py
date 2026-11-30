"""v0.4.25 part I (I3, I4): the recheck never reads a failed match as "no findings".

I3: the threads go to jq through a file, never argv, so a long PR (1000 threads) is read; a jq
step in the finding path that fails makes the round incomplete: exit non-zero, nothing resolved.
I4: ties at one file and line break by crid and message; a spec-line-failed finding claims only
its exact crid (spec lines do not move with code fixes).
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest
from test_neutral import check
from test_pr_review import FAILED, TICKS, Case, crid, review, thread
from test_review_recheck_g import FAST, FIX, earlier, finding, reply, statuses


def many_threads(count: int) -> tuple[dict[str, object], ...]:
    """`count` active earlier threads, each on its own long-named file the round does not review."""
    out = []
    for tid in range(1000, 1000 + count):
        found = thread(tid, f"\U0001f7e0 **major** — old {tid}.\n\n`crid:{tid:012x}`")
        found["threadContext"] = {"filePath": f"/far/{'deep/' * 30}f{tid}.py",
                                  "rightFileStart": {"line": 3}}
        out.append(found)
    return tuple(out)


def test_a_thousand_threads_are_read_and_the_findings_posted() -> None:
    case = Case(threads=many_threads(1000))
    code, err, posted, _ = review(reply(finding(3, "blocker")), case)
    assert code == 0, err
    assert "still wrong at 3." in posted, (err, posted[-2000:])


def failing_match() -> str:
    """A BASH_ENV file whose jq fails on the recheck's matching filter only."""
    path = Path(tempfile.mkdtemp()) / "env.sh"
    path.write_text('jq() { case "$*" in *"def rank"*) return 5;; esac; command jq "$@"; }\n',
                    encoding="utf-8")
    return str(path)


def test_a_failed_match_fails_the_round_and_resolves_nothing() -> None:
    case = Case(threads=(earlier(16, 10),), env=(("BASH_ENV", failing_match()),))
    code, err, posted, _ = review(reply(finding(3)), case)
    assert code != 0, err
    assert statuses(posted, 16) == [], posted
    assert "auto-resolve SKIPPED" in err, err


def round_posts(found: list[dict[str, object]], near: int) -> list[str]:
    threads = (earlier(16, near), earlier(48, 30))
    case = Case(base="HEAD~1", fix=FIX, threads=threads, review_keys=FAST)
    code, err, posted, _ = review(reply(*found), case)
    assert code == 0, err
    return sorted(line for line in posted.splitlines()
                  if line.startswith(("thread-post\t", "thread-status\t")))


@pytest.mark.parametrize(("line", "near", "messages"), [
    (12, 10, ("first at 12.", "second at 12.")),  # one crid (the code), two messages
    (1, 3, ("the same text.", "the same text.")),  # line 1: crid by rule, so two crids
])
def test_two_findings_at_one_line_give_the_same_round_in_any_order(
        line: int, near: int, messages: tuple[str, str]) -> None:
    serious = {"class": "security"}
    one = finding(line, **serious, rule="slug-a", message=messages[0])
    two = finding(line, **serious, rule="slug-b", message=messages[1])
    assert round_posts([one, two], near) == round_posts([two, one], near)


SPEC_LINES = ["# Spec", *[f"text {n}" for n in range(2, 39)], "## Acceptance criteria",
              "- AC-1 the first line", "", "- AC-2 the second line"]  # AC-1 at 40, AC-2 at 42
SPEC_FILE = "work/changes/demo/spec.md"


def test_a_failed_spec_line_never_claims_a_nearby_spec_thread() -> None:
    spec = "\n".join(SPEC_LINES) + "\n"
    footer = crid(f"{SPEC_FILE}|- AC-1 the first line")
    s1 = thread(16, f"\U0001f7e0 **major** — S1 failed.\n\n`crid:{footer}`")
    s1["threadContext"] = {"filePath": f"/{SPEC_FILE}", "rightFileStart": {"line": 40}}
    s2 = {**FAILED, "file": SPEC_FILE, "line": 42, "message": "S2 now fails."}
    case = Case(spec=spec, base="HEAD~2", fix=FIX, threads=(s1,), review_keys=FAST)
    code, err, posted, _ = review({**reply(s2), "spec": TICKS}, case)
    assert code == 0, err
    own = crid(f"{SPEC_FILE}|- AC-2 the second line")
    bodies = [json.loads(line.split("\t", 1)[1]) for line in posted.splitlines()
              if line.startswith("thread-post\t") and "S2 now fails." in line]
    assert len(bodies) == 1 and f"crid:{own}" in bodies[0]["text"], posted
    assert len(statuses(posted, 16)) == 1, posted  # S1 passes now: resolved


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
