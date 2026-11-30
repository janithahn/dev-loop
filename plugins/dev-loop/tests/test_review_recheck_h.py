"""v0.4.25 part H (H1, H2, H5): the recheck reads its threads honestly and matches re-files fairly.

H1: an empty (or whitespace) threads body is a failed read: the filter is off, every finding kept.
H2: a finding whose crid names an active earlier thread claims it first; only then do the other
blockers/majors claim the nearest unclaimed earlier thread within 5 lines, same severity first.
The result does not depend on the order the findings come in.
H5: through pr-review.sh, the synthesised spec major is anchored at its spec.md line only when the
PR's diff of spec.md holds that line.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_neutral import check
from test_pr_review import Case, crid, review, thread
from test_review_recheck_g import FAST, FIX, earlier, finding, reply, statuses


def refile_of(tid: int, line: int, sev: str = "major") -> dict[str, object]:
    """An earlier thread on a.py:<line> whose crid is the one its exact re-file gets."""
    footer = crid(f"a.py|v{line} = {line}")
    found = thread(tid, f"\U0001f7e0 **{sev}** — old {tid}.\n\n`crid:{footer}`")
    found["threadContext"] = {"filePath": "/a.py", "rightFileStart": {"line": line}}
    return found


@pytest.mark.parametrize("body", ["", " \n\t"])
def test_an_empty_threads_body_turns_the_filter_off(body: str) -> None:
    env = (("FAKE_THREADS_EMPTY", "1"),) if not body else (("FAKE_THREADS_BODY", body),)
    case = Case(base="HEAD~1", fix=FIX, review_keys=FAST, env=env)
    code, err, posted, _ = review(reply(finding(3, file="pkg/b.py")), case)
    assert code == 0, err
    assert "filter OFF" in err and "dropped" not in err, err
    assert "still wrong at 3." in posted and "recheck filter OFF" in posted, posted


def test_an_exact_refile_claims_its_thread_before_a_nearby_new_blocker() -> None:
    case = Case(base="HEAD~1", fix=FIX, threads=(refile_of(16, 10),), review_keys=FAST)
    new = finding(12, "blocker", **{"class": "security"})
    code, err, posted, _ = review(reply(new, finding(10)), case)
    assert code == 0, err
    assert "still wrong at 12." in posted, posted  # the new blocker is posted
    assert "still wrong at 10." not in posted and statuses(posted, 16) == [], posted  # X open


def test_a_refile_claims_the_thread_of_its_own_severity() -> None:
    threads = (earlier(16, 10, "blocker"), earlier(48, 14, "major"))
    case = Case(base="HEAD~1", fix=FIX, threads=threads, review_keys=FAST)
    code, err, posted, _ = review(reply(finding(13, "blocker")), case)
    assert code == 0, err
    assert statuses(posted, 16) == [], posted  # X's defect stands: X stays open
    assert len(statuses(posted, 48)) == 1, posted  # Z was fixed: resolved


def outcome(found: list[dict[str, object]]) -> tuple[list[str], list[str]]:
    threads = (refile_of(16, 10), earlier(48, 20))
    case = Case(base="HEAD~1", fix=FIX, threads=threads, review_keys=FAST)
    code, err, posted, _ = review(reply(*found), case)
    assert code == 0, err
    lines = posted.splitlines()
    return (sorted(line for line in lines if line.startswith("thread-post\t")),
            sorted(line for line in lines if line.startswith("thread-status\t")))


def test_the_order_of_the_findings_does_not_change_the_round() -> None:
    serious = {"class": "security"}
    found = [finding(12, "blocker", **serious), finding(10), finding(18, **serious),
             finding(22, **serious)]
    first, second = outcome(found), outcome(found[::-1])
    assert first == second, (first, second)
    assert any("still wrong at 12." in line for line in first[0]), first


SPEC_L40 = ["# Spec", "", "intro", *[f"text {n}" for n in range(4, 39)],
            "## Acceptance criteria", "- AC-1 the line"]  # the done-when line is line 40


def spec_major(edit: int) -> dict[str, object]:
    """The thread posted for S1 ticked failed when the PR edits spec.md line `edit` only."""
    base = "\n".join(SPEC_L40) + "\n"
    edited = [*SPEC_L40[:edit - 1], SPEC_L40[edit - 1] + " edited", *SPEC_L40[edit:]]
    case = Case(spec=base, spec_on_target=True, pr_spec="\n".join(edited) + "\n")
    spec = [{"id": "S1", "status": "failed", "evidence": "no"}]
    code, err, posted, _ = review({**reply(), "spec": spec}, case)
    assert code == 0, err
    bodies = [json.loads(line.split("\t", 1)[1]) for line in posted.splitlines()
              if line.startswith("thread-post\t") and "S1 ticked failed" in line]
    assert len(bodies) == 1, posted
    return bodies[0]


def test_a_spec_edit_away_from_the_failed_line_posts_its_major_on_the_pr() -> None:
    assert spec_major(3)["file"] == "", spec_major


def test_a_spec_edit_at_the_failed_line_anchors_its_major() -> None:
    made = spec_major(40)
    assert (made["file"], made["line"]) == ("work/changes/demo/spec.md", 40), made


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
