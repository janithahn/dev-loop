"""v0.4.25 part G (G1, G2): the fast-track recheck never loses a finding and never hides one.

G1: a re-filed blocker/major claims the nearest UNCLAIMED active earlier blocker/major in its file
within 5 lines, either severity; one that claims none in a file that still has an unclaimed earlier
thread is kept and posted, and that file's earlier threads are not auto-resolved this round.
G2: a threads body that does not parse is a failed read: the filter is off, every finding kept.
G3: a synthesised spec major is anchored at its spec.md line only when that line is inside one of
the PR's diff hunks for spec.md; else it goes on the PR itself.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_pr_review import B_REPLY, FINDING, Case, git, review, thread

from dev_loop.review import review_verdict
from test_review_stall import MET

FAST = "  fast_track: true\n"
FIX = "".join(f"v{n} = {n}\n" for n in range(1, 41))  # 40 distinct lines at the fix commit


def earlier(tid: int, line: int, sev: str = "major") -> dict[str, object]:
    found = thread(tid, f"\U0001f7e0 **{sev}** — old {tid}.\n\n`crid:{tid:012x}`")
    found["threadContext"] = {"filePath": "/a.py", "rightFileStart": {"line": line}}
    return found


def finding(line: int, sev: str = "major", **more: str) -> dict[str, object]:
    return {**FINDING, "line": line, "severity": sev, "rule": "other-slug",
            "message": f"still wrong at {line}.", **more}


def reply(*found: dict[str, object]) -> dict[str, object]:
    return {**B_REPLY, "verdict": "CHANGES_REQUESTED", "findings": list(found), "spec": MET}


def statuses(posted: str, tid: int) -> list[str]:
    return [line for line in posted.splitlines()
            if line.startswith("thread-status\t") and f'"thread":"{tid}"' in line]


def test_a_new_serious_major_far_from_a_fixed_one_is_posted() -> None:
    case = Case(base="HEAD~1", fix=FIX, threads=(earlier(16, 10),), review_keys=FAST)
    code, err, posted, _ = review(reply(finding(150, **{"class": "security"})), case)
    assert code == 0, err
    assert "still wrong at 150." in posted, posted  # posted, not folded into the old thread


def test_a_claimed_thread_does_not_lose_the_next_finding() -> None:
    threads = (earlier(16, 10), earlier(48, 30))
    case = Case(base="HEAD~1", fix=FIX, threads=threads, review_keys=FAST)
    code, err, posted, _ = review(reply(finding(10), finding(12)), case)
    assert code == 0, err
    assert "dropped" not in err, err
    assert "still wrong at 12." in posted, posted  # kept and posted
    assert "still wrong at 10." not in posted  # it is thread 16's re-file
    assert statuses(posted, 16) == [] and statuses(posted, 48) == [], posted  # none resolved
    assert "2 finding(s) this run" in posted, posted


def test_a_severity_change_a_few_lines_off_is_the_same_finding() -> None:
    case = Case(base="HEAD~1", fix=FIX, threads=(earlier(16, 2),), review_keys=FAST)
    code, err, posted, _ = review(reply(finding(6, "blocker")), case)
    assert code == 0, err
    assert "dropped" not in err, err
    assert "still wrong at 6." not in posted and statuses(posted, 16) == [], posted
    assert "1 finding(s) this run" in posted, posted


def test_a_threads_body_that_does_not_parse_turns_the_filter_off() -> None:
    case = Case(base="HEAD~1", fix=FIX, review_keys=FAST,
                env=(("FAKE_THREADS_BODY", "not json"),))
    code, err, posted, _ = review(reply(finding(3, file="pkg/b.py")), case)
    assert code == 0, err
    assert "filter OFF" in err and "dropped" not in err, err
    assert "still wrong at 3." in posted and "recheck filter OFF" in posted, posted


def test_a_threads_body_of_the_wrong_shape_turns_the_filter_off() -> None:
    case = Case(base="HEAD~1", fix=FIX, review_keys=FAST,
                env=(("FAKE_THREADS_BODY", '{"value": 1}'),))
    code, err, posted, _ = review(reply(finding(3, file="pkg/b.py")), case)
    assert code == 0 and "filter OFF" in err and "still wrong at 3." in posted, (err, posted)


SPEC_40 = ["# Spec", "", "intro", *[f"text {n}" for n in range(4, 41)],
           "## Acceptance criteria", "- AC-1 the line"]  # the done-when line is line 42


def synthesised_at(tmp_path: Path, edit: int) -> dict[str, object]:
    """The major synthesised for S1 ticked failed, the PR having edited spec.md line `edit`."""
    git(tmp_path, "init", "-q")
    (tmp_path / "spec.md").write_text("\n".join(SPEC_40) + "\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    edited = [*SPEC_40[:edit - 1], SPEC_40[edit - 1] + " edited", *SPEC_40[edit:]]
    (tmp_path / "spec.md").write_text("\n".join(edited) + "\n", encoding="utf-8")
    changed = review_verdict.hunk_lines(git(tmp_path, "diff"))
    reply = {"findings": [], "spec": [{"id": "S1", "status": "failed", "evidence": "no"}]}
    assert review_verdict.synthesise(reply, review_verdict.places(["spec.md"]), changed) == ["S1"]
    return reply["findings"][0]


def test_a_spec_line_outside_the_hunks_gets_its_major_on_the_pr(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    made = synthesised_at(tmp_path, edit=3)
    assert (made["line"], made.get("pr_level")) == (42, True), made  # noqa: PLR2004


def test_a_spec_line_inside_a_hunk_is_anchored_at_it(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    made = synthesised_at(tmp_path, edit=40)  # line 42 is in the hunk's context
    assert (made["file"], made["line"]) == ("spec.md", 42) and "pr_level" not in made, made


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
