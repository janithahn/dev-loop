"""v0.4.25 part F (F7, F8, F9, F11): the fast-track recheck keeps a re-filed finding, a failed
threads read turns its filter off, the synthesised major posts where the host takes it, and a pass
with no reply is reported as a rate limit / timeout, not a contract break.

F7: the fix rewrites the flagged line, so a re-filed major gets a new crid; one at the same file
with an active earlier blocker/major of its severity (or within 3 lines) is that finding: kept,
its old thread left open, counted in the round. F8: with no threads read every finding is kept and
the summary says so. F9: a spec.md off the PR's diff gets its major PR-level (no file).
"""

from __future__ import annotations

import json
from pathlib import Path

from test_neutral import check
from test_pr_review import B_REPLY, FINDING, Case, review, thread
from test_review_stall import FAILED_BOTH, MET

FAST = "  fast_track: true\n"
FIX = "x = 2\ny = 3\nz = 4\n"  # the fix commit rewrites line 2, where the major was


def earlier(line: int = 2, sev: str = "major") -> dict[str, object]:
    found = thread(7, f"\U0001f7e0 **{sev}** — y is wrong.\n\n`crid:0123456789ab`")
    found["threadContext"] = {"filePath": "/a.py", "rightFileStart": {"line": line}}
    return found


def refiled(line: int = 2, sev: str = "major", file: str = "a.py") -> dict[str, object]:
    found = {**FINDING, "file": file, "line": line, "severity": sev, "rule": "other-slug",
             "message": "y is still wrong."}
    return {**B_REPLY, "verdict": "CHANGES_REQUESTED", "findings": [found], "spec": MET}


def statuses(posted: str) -> list[str]:
    return [line for line in posted.splitlines()
            if line.startswith("thread-status\t") and '"thread":"7"' in line]


def test_a_refiled_major_on_a_rewritten_line_is_kept_and_its_thread_stays_open() -> None:
    case = Case(base="HEAD~1", fix=FIX, threads=(earlier(),), review_keys=FAST)
    code, err, posted, _ = review(refiled(), case)
    assert code == 0, err
    assert "dropped" not in err, err
    assert statuses(posted) == [], posted  # the old thread is not resolved
    assert "y is still wrong." not in posted  # it is that thread: no duplicate posted
    assert "1 finding(s) this run" in posted, posted  # the round is not clean


def test_a_refiled_finding_within_three_lines_of_any_earlier_major_is_kept() -> None:
    case = Case(base="HEAD~1", fix=FIX, threads=(earlier(line=2),), review_keys=FAST)
    code, err, posted, _ = review(refiled(line=3, sev="blocker"), case)
    assert code == 0 and "dropped" not in err and statuses(posted) == [], (err, posted)


def test_a_new_style_major_elsewhere_is_still_dropped() -> None:
    case = Case(base="HEAD~1", fix=FIX, threads=(earlier(),), review_keys=FAST)
    code, err, posted, _ = review(refiled(file="pkg/b.py"), case)
    assert code == 0 and "dropped 1" in err, err
    assert "0 finding(s) this run" in posted


def test_a_failed_threads_read_turns_the_recheck_filter_off() -> None:
    case = Case(base="HEAD~1", fix=FIX, threads=(earlier(),), review_keys=FAST,
                env=(("FAKE_FAIL_THREADS", "1"),))
    code, err, posted, _ = review(refiled(file="pkg/b.py"), case)
    assert code == 0, err
    assert "filter OFF" in err and "dropped" not in err, err
    assert "y is still wrong." in posted and "1 finding(s) this run" in posted, posted
    assert "recheck filter OFF: the threads read failed" in posted


def synthesised(posted: str) -> list[dict[str, object]]:
    posts = [json.loads(line.split("\t", 1)[1]) for line in posted.splitlines()
             if line.startswith("thread-post\t")]
    return [p for p in posts if "Synthesised by the harness" in p["text"]]


def test_a_spec_off_the_diff_gets_its_major_on_the_pr_itself() -> None:
    reply = {**B_REPLY, "verdict": "CHANGES_REQUESTED", "findings": [], "spec": FAILED_BOTH}
    code, err, posted, _ = review(reply, Case(spec_on_target=True))
    assert code == 0, err
    made = synthesised(posted)
    assert len(made) == 2 and all(p["file"] == "" for p in made), made  # noqa: PLR2004
    code, err, posted, _ = review(reply)  # spec.md in the diff: anchored at its line
    assert code == 0, err
    assert {p["file"] for p in synthesised(posted)} == {"work/changes/demo/spec.md"}


def test_a_pass_with_no_reply_is_a_rate_limit_not_a_contract_break() -> None:
    code, err, posted, fakes = review("rate limited, try later")
    assert code == 1, err
    (fail,) = [line for line in err.splitlines() if line.startswith("FAIL:")]
    assert "rate-limit" in fail and "contract" not in fail, fail
    assert "broke the output contract" not in (fakes / "args_a.txt").read_text("utf-8")
    assert "Verdict refused" not in posted and "rate-limit" in posted


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
