"""The review round never stalls on its own verdict format, and a fast-track fix is rechecked
(v0.4.25 part D1, D2).

D1: a done-when line ticked failed with no spec-line-failed major gets a major synthesised from
the line, posted like any other finding; any other schema fault retries the pass once with the
fault fed back, and a second failure ends the round incomplete, naming the field.
D2: under fast track, a follow-up round is the one recheck: it may re-file earlier findings and
file new law, security or crash findings; anything else it files is dropped, said in one line.
"""

from __future__ import annotations

import json
from pathlib import Path

from dev_loop.review import review_verdict
from test_pr_review import B_REPLY, FINDING, SPEC, Case, crid, git, review, thread

FAILED_BOTH = [
    {"id": "S1", "status": "failed", "evidence": "no code"},
    {"id": "S2", "status": "failed", "evidence": "no test"},
]
MET = [{"id": "S1", "status": "met", "evidence": "a.py:1"},
       {"id": "S2", "status": "met", "evidence": "a.py:1"}]


def test_failed_lines_with_no_major_complete_the_round_with_synthesised_majors() -> None:
    reply = {**B_REPLY, "verdict": "CHANGES_REQUESTED", "findings": [FINDING],
             "spec": FAILED_BOTH}
    code, err, posted, _ = review(reply)
    assert code == 0, err
    assert "attempt 1/" not in err  # the pass is never thrown away or rerun for it
    said = [line for line in err.splitlines() if "synthesised" in line]
    assert len(said) == 1 and "S1" in said[0] and "S2" in said[0], err
    posts = [json.loads(line.split("\t", 1)[1]) for line in posted.splitlines()
             if line.startswith("thread-post\t")]
    made = [p for p in posts if "Synthesised by the harness" in p["text"]]
    assert len(made) == 2, posted  # one thread per line: each anchored at its own spec line
    assert {p["file"] for p in made} == {"work/changes/demo/spec.md"}
    assert sorted(p["line"] for p in made) == [4, 5]
    assert "**major**" in made[0]["text"] and "AC-1 the first line" in posted
    assert "m. fix." in posted  # the reviewer's own finding is posted too
    assert "Spec: 0/2 met" in posted


def test_a_verdict_malformed_twice_is_incomplete_and_names_the_field() -> None:
    bad = {**B_REPLY, "verdict": "CHANGES_REQUESTED", "spec": MET,
           "findings": [{k: v for k, v in FINDING.items() if k != "severity"}]}
    code, err, posted, fakes = review(bad)
    assert code == 1, err
    fail = [line for line in err.splitlines() if line.startswith("FAIL:")]
    assert fail and "findings[0].severity" in fail[-1], err
    # the retry was told what broke
    assert "findings[0].severity" in (fakes / "args_a.txt").read_text("utf-8")
    assert "INCOMPLETE" in posted


def test_synthesise_unit_names_the_line_and_its_place(tmp_path: Path) -> None:
    spec = tmp_path / "spec.md"
    spec.write_text(SPEC.replace("- AC-2 the second line", "- AC-2 the second\n  line wrapped"),
                    encoding="utf-8")
    places = review_verdict.places([str(spec)])
    assert places == [(str(spec), 4, "AC-1 the first line"),
                      (str(spec), 5, "AC-2 the second line wrapped")]
    reply = {"findings": [{**FINDING, "severity": "major", "rule": "spec-line-failed",
                           "spec_id": "S1", "message": "S1 no."}], "spec": FAILED_BOTH}
    assert review_verdict.synthesise(reply, places) == ["S2"]  # S1 already has its major
    made = reply["findings"][-1]
    assert (made["spec_id"], made["line"], made["severity"]) == ("S2", 5, "major")
    assert review_verdict.errors({**B_REPLY, "verdict": "CHANGES_REQUESTED", **reply}, 2) == []


# --- D2: the fast-track recheck ---

EARLIER = thread(5, f"\U0001f7e0 **major** — old.\n\n`crid:{crid('a.py|x')}`")


def recheck_reply() -> dict[str, object]:
    found = [
        {**FINDING, "severity": "major", "message": "refiled earlier."},  # crid a.py|x: earlier
        {**FINDING, "rule": "y", "severity": "major", "message": "new style major."},
        {**FINDING, "rule": "z", "severity": "major", "class": "security",
         "message": "new security major."},
        {**FINDING, "rule": "w", "message": "new minor."},
    ]
    return {**B_REPLY, "verdict": "CHANGES_REQUESTED", "findings": found, "spec": MET}


def test_fast_track_recheck_keeps_earlier_and_serious_findings_only() -> None:
    case = Case(base="HEAD~1", threads=(EARLIER,), review_keys="  fast_track: true\n")
    code, err, posted, fakes = review(recheck_reply(), case)
    assert code == 0, err
    assert "FAST-TRACK RECHECK" in (fakes / "args_a.txt").read_text("utf-8")
    assert "new security major." in posted
    assert "new style major." not in posted and "new minor." not in posted
    assert "fast-track recheck: dropped 2" in err
    assert not [line for line in posted.splitlines()  # the earlier thread is kept open
                if line.startswith("thread-status\t") and '"thread":"5"' in line]
    stdout = (fakes / "stdout.txt").read_text("utf-8")
    head = git(fakes.parent / "repo", "rev-parse", "HEAD")
    assert f"Reviewed: {head}" in stdout  # its clean result can be set on the new head


def test_a_follow_up_without_fast_track_drops_nothing() -> None:
    code, err, posted, fakes = review(recheck_reply(), Case(base="HEAD~1", threads=(EARLIER,)))
    assert code == 0, err
    assert "new style major." in posted and "new minor." in posted
    assert "FAST-TRACK" not in (fakes / "args_a.txt").read_text("utf-8")


def test_the_review_skill_runs_the_one_recheck() -> None:
    skill = Path(__file__).resolve().parents[1] / "skills/review/SKILL.md"
    text = " ".join(skill.read_text(encoding="utf-8").split())
    for needle in ("at most one recheck", "reviews only the fix commits",
                   "sets the status on the new head", "no third round"):
        assert needle in text, needle
