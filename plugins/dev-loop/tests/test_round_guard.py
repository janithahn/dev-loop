"""V23: on the local host a round is recorded only behind a clean `review-run` of its PR."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from test_record import LESSON, ROUND, make

from dev_loop.records import pin_moves, record, round_guard

PR = "c2425df1f07d"
PAIRS = [f"{k}={v}" for k, v in ROUND.items() if k != "pr"] + [f"pr={PR}"]


def local(root: Path, extra: str = "") -> Path:
    (root / "dev-loop.yaml").write_text(
        "version: 1\npaths:\n  changes: work/log\n  archive: work/log/archive\n"
        f"host:\n  provider: local\n{extra}", encoding="utf-8")
    return make(root, "x")


def ran(folder: Path, rc: int, pr: str = PR, head: str = "a" * 40) -> None:
    run = {"kind": "review-run", "pr": pr, "head": head, "base": "full", "rc": rc}
    with (folder / "host.jsonl").open("a", encoding="utf-8") as file:
        file.write(json.dumps(run) + "\n")


def test_refused_after_a_failed_review_run(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = local(root)
    ran(folder, 0)
    ran(folder, 1)
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *PAIRS])
    assert stop.value.code == 2
    assert f"no clean review-run for {PR}" in capsys.readouterr().err
    assert not (folder / "records.jsonl").exists()


def test_refused_with_no_review_run(root: Path) -> None:
    local(root)
    with pytest.raises(SystemExit):
        record.main(["x", "round", *PAIRS])


def test_allowed_after_a_clean_review_run(root: Path) -> None:
    folder = local(root)
    ran(folder, 1)
    ran(folder, 0)
    ran(folder, 1, pr="0" * 12)  # another PR's failure does not count
    assert record.main(["x", "round", *PAIRS]) == 0


def test_allowed_with_the_subagent_fallback(root: Path) -> None:
    local(root, "review:\n  fallback: subagent\n")
    assert record.main(["x", "round", *PAIRS]) == 0


def lessons(folder: Path, count: int) -> None:
    for _ in range(count):
        record.append(folder, "x", {"kind": "lesson", **{k: v for k, v in LESSON.items()}})


def test_lessons_logged_count_must_match_the_lessons(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = local(root)
    lessons(folder, 1)
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "lessons-logged", "count=6"])
    assert stop.value.code == 2
    assert "count=6 but 1 lesson records" in capsys.readouterr().err
    assert record.main(["x", "lessons-logged", "count=1"]) == 0


FIXED = [p for p in PAIRS if not p.startswith("fixed=")] + ["fixed=1"]
GIT = ["git", "-c", "user.name=t", "-c", "user.email=noreply@example.com"]
FIRST = {"src/a.py": "x = 1\n", "tests/test_a.py": "def test_a():\n    assert run() == 1\n"}


def commit(root: Path, files: dict[str, str]) -> str:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    subprocess.run([*GIT, "-C", str(root), "add", "-A", "--", *files], check=True)
    subprocess.run([*GIT, "-C", str(root), "commit", "-q", "-m", "m"], check=True)
    head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], check=True,
                          capture_output=True, text=True)
    return head.stdout.strip()


def integration(root: Path, sha: str) -> None:
    subprocess.run(["git", "-C", str(root), "update-ref", "refs/remotes/origin/main", sha],
                   check=True)


def started(root: Path) -> tuple[Path, str]:
    """A project whose integration ref holds FIRST, and a review-run at that head."""
    folder = local(root, 'size:\n  production: ["src/**"]\n')
    base = commit(root, FIRST)
    integration(root, base)
    ran(folder, 0, head=base)
    return folder, base


def test_refused_when_the_fix_cut_an_assertion(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder, _ = started(root)
    commit(root, {"tests/test_a.py": "def test_a():\n    assert run() == 2\n"})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2
    assert "the fix cut an assertion (assert run() == 1)" in capsys.readouterr().err
    assert not (folder / "records.jsonl").exists()
    commit(root, {"tests/test_a.py": FIRST["tests/test_a.py"] + "def test_b():\n"
                  "    assert run() == 2\n"})
    assert record.main(["x", "round", *FIXED]) == 0


def test_refused_when_a_source_fix_adds_no_test(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    started(root)
    commit(root, {"src/a.py": "x = 2\n"})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2
    err = capsys.readouterr().err
    assert "fixed=1: source changed since" in err and "no test was added" in err
    commit(root, {"tests/test_a.py": FIRST["tests/test_a.py"] + "def test_b():\n"
                  "    assert True\n"})
    assert record.main(["x", "round", *FIXED]) == 0


def test_a_record_only_fix_needs_no_test(root: Path) -> None:
    started(root)
    commit(root, {"NOTES.md": "n\n", "work/log/x/design.md": "d\n"})
    assert record.main(["x", "round", *FIXED]) == 0


def test_a_pr_may_correct_a_test_a_fix_round_added(root: Path) -> None:
    folder = local(root, 'size:\n  production: ["src/**"]\n')
    first = commit(root, FIRST)
    ran(folder, 0, head=first)
    added = commit(root, {"tests/test_b.py": "def test_b():\n    assert run() == 1\n"})
    ran(folder, 0, head=added)
    commit(root, {"src/a.py": "x = 2\n", "tests/test_b.py": "def test_b():\n"
                  "    assert run() == 2\n"})
    assert record.main(["x", "round", *FIXED]) == 0


def test_a_test_the_pr_had_when_first_reviewed_is_kept(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = local(root, 'size:\n  production: ["src/**"]\n')
    integration(root, commit(root, {"src/a.py": "x = 1\n"}))  # the test is not on integration
    ran(folder, 0, head=commit(root, FIRST))
    commit(root, {"tests/test_a.py": "def test_a():\n    assert run() == 2\n"})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2
    assert "the fix cut an assertion (assert run() == 1)" in capsys.readouterr().err


def test_a_base_that_is_no_commit_is_not_passed_to_git(root: Path) -> None:
    local(root, "review:\n  fallback: subagent\n")
    pairs = [p for p in PAIRS if not p.startswith("base=")] + ["base=--output=x"]
    assert record.main(["x", "round", *pairs]) == 0
    assert not (root / "x").exists()


WORDS = "the loop settles a case the proposal does not answer"


def pause(thread: int, cites: str = WORDS) -> list[str]:
    return ["x", "pause", f"pr={PR}", f"thread={thread}", f"cites={cites}", "why=breaks it"]


def proposed(folder: Path, text: str = WORDS) -> None:
    (folder / "proposal.md").write_text(f"# P\n\n{text.replace(' ', chr(10), 3)}\n", encoding="utf-8")


def test_a_pause_must_copy_words_the_proposal_holds(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = local(root)
    proposed(folder)
    with pytest.raises(SystemExit) as stop:
        record.main(pause(1, "words that appear nowhere in any file"))
    assert stop.value.code == 2
    assert "pause: no such words in proposal.md or a governance file" in capsys.readouterr().err
    assert not (folder / "records.jsonl").exists()
    assert record.main(pause(1)) == 0
    assert "Paused: PR" in (folder / "status.md").read_text(encoding="utf-8")


def test_a_pause_may_cite_a_governance_file(root: Path) -> None:
    folder = local(root, "review:\n  governance: [rules/*.md]\n")
    (root / "rules").mkdir()
    (root / "rules" / "a.md").write_text(f"x {WORDS} y", encoding="utf-8")
    proposed(folder, "nothing relevant at all in this proposal")
    assert record.main(pause(1)) == 0


def test_a_pause_of_under_20_characters_is_refused(root: Path) -> None:
    folder = local(root)
    proposed(folder)
    with pytest.raises(SystemExit) as stop:
        record.main(pause(1, "the loop settles"))
    assert stop.value.code == 2


def test_a_local_round_with_an_unpaused_active_thread_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = local(root)
    proposed(folder)
    ran(folder, 0)
    pairs = [p for p in PAIRS if not p.startswith("active=")] + ["active=2"]
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *pairs])
    assert stop.value.code == 2
    assert "active=2 but 0 paused" in capsys.readouterr().err
    assert record.main(pause(1)) == 0
    assert record.main(pause(2)) == 0
    assert record.main(["x", "round", *pairs]) == 0


def test_a_hosted_round_may_leave_a_thread_active(root: Path) -> None:
    (root / "dev-loop.yaml").write_text(
        "version: 1\npaths:\n  changes: work/log\n  archive: work/log/archive\n", encoding="utf-8")
    make(root, "x")
    pairs = [p for p in PAIRS if not p.startswith("active=")] + ["active=2"]
    assert record.main(["x", "round", *pairs]) == 0


def test_a_hosted_round_1_base_is_the_review_base_not_a_fix_anchor(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """v0.4.20 D: no review-run, round 1's base is what the review diffed against: no fix check."""
    (root / "dev-loop.yaml").write_text(
        "version: 1\npaths:\n  changes: work/log\n  archive: work/log/archive\n"
        'size:\n  production: ["src/**"]\n', encoding="utf-8")
    make(root, "x")
    base = commit(root, FIRST)
    integration(root, base)
    commit(root, {"tests/test_a.py": "def test_a():\n    assert run() == 2\n"})
    pairs = [p for p in FIXED if not p.startswith("base=")] + [f"base={base}"]
    assert record.main(["x", "round", *pairs]) == 0
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *[p for p in pairs if p != "round=1"], "round=2"])
    assert stop.value.code == 2
    assert "the fix cut an assertion (assert run() == 1)" in capsys.readouterr().err


def test_a_hosted_round_1_source_fix_still_needs_a_test(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review major 5: round 1 with no review-run skips only the cut-assertion check."""
    (root / "dev-loop.yaml").write_text(
        "version: 1\npaths:\n  changes: work/log\n  archive: work/log/archive\n"
        'size:\n  production: ["src/**"]\n', encoding="utf-8")
    make(root, "x")
    base = commit(root, FIRST)
    commit(root, {"src/a.py": "x = 2\n"})
    pairs = [p for p in FIXED if not p.startswith("base=")] + [f"base={base}"]
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *pairs])
    assert stop.value.code == 2
    assert "no test was added" in capsys.readouterr().err


def test_fast_track_sees_a_moved_integration_branch(
    root: Path, tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """The cached value follows origin/<integration>, not only the config file's mtime."""
    config = "version: 1\nbranches: {integration: trunk-x}\n"
    commit(root, {"dev-loop.yaml": config})
    bare, clone = (tmp_path_factory.mktemp(n) / "r" for n in ("bare", "clone"))
    subprocess.run(["git", "init", "-q", "-b", "main", "--bare", str(bare)], check=True)
    subprocess.run(["git", "-C", str(root), "remote", "add", "origin", str(bare)], check=True)
    subprocess.run(["git", "-C", str(root), "push", "-q", "origin", "HEAD:trunk-x"], check=True)
    subprocess.run(["git", "-C", str(root), "fetch", "-q", "origin"], check=True)
    assert round_guard.fast_track(root) is False
    subprocess.run(["git", "clone", "-q", "-b", "trunk-x", str(bare), str(clone)], check=True)
    commit(clone, {"dev-loop.yaml": config + "review: {fast_track: true}\n"})
    subprocess.run(["git", "-C", str(clone), "push", "-q", "origin", "trunk-x"], check=True)
    subprocess.run(["git", "-C", str(root), "fetch", "-q", "origin"], check=True)
    assert (root / "dev-loop.yaml").read_text(encoding="utf-8") == config  # untouched
    assert round_guard.fast_track(root) is True


def hosted(root: Path, extra: dict[str, str] | None = None) -> str:
    """A hosted project (no review-run records) whose integration ref holds FIRST: the fork."""
    (root / "dev-loop.yaml").write_text(
        "version: 1\npaths:\n  changes: work/log\n  archive: work/log/archive\n"
        'size:\n  production: ["src/**"]\n', encoding="utf-8")
    make(root, "x")
    fork = commit(root, FIRST | (extra or {}))
    integration(root, fork)
    return fork


def integration_moves(root: Path, fork: str, files: dict[str, str], *, merge: bool) -> None:
    """The integration branch commits `files` after the fork; the PR merges it when `merge`."""
    git = [*GIT, "-C", str(root)]
    subprocess.run([*git, "checkout", "-q", "-b", "integ", fork], check=True)
    integration(root, commit(root, files))
    subprocess.run([*git, "checkout", "-q", "-"], check=True)
    if merge:
        subprocess.run([*git, "merge", "-q", "--no-edit", "integ"], check=True)


def round_2(anchor: str) -> list[str]:
    pairs = [p for p in FIXED if p != "round=1" and not p.startswith("base=")]
    return [*pairs, "round=2", f"base={anchor}"]


def test_an_assertion_the_integration_branch_changed_is_no_cut_by_the_fix(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """v0.4.28: the PR merged the integration branch, which had reworded an assertion since the
    fork: the merge brought that, the fix did not cut it. The fix cutting the assertion the
    merge brought in is still refused."""
    fork = hosted(root)
    anchor = commit(root, {"tests/test_b.py": "def test_b():\n    assert other() == 1\n"})
    integration_moves(root, fork, {"tests/test_a.py": "def test_a():\n    assert run() == 2\n"},
                      merge=True)
    assert record.main(["x", "round", *round_2(anchor)]) == 0
    commit(root, {"tests/test_a.py": "def test_a():\n    pass\n"})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *round_2(anchor)])
    assert stop.value.code == 2
    assert "the fix cut an assertion (assert run() == 2)" in capsys.readouterr().err


def test_an_unmerged_integration_assertion_is_no_cut(root: Path) -> None:
    """Review 1 blocker: the integration branch gained an assertion the PR has not merged."""
    fork = hosted(root)
    anchor = commit(root, {"tests/test_b.py": "def test_b():\n    assert other() == 1\n"})
    integration_moves(root, fork, {"tests/test_c.py": "def test_c():\n    assert y() == 1\n"},
                      merge=False)
    commit(root, {"tests/test_b.py": "def test_b():\n    assert other() == 1\n"
                  "    assert other() > 0\n"})
    assert record.main(["x", "round", *round_2(anchor)]) == 0


def test_a_cut_matching_a_line_integration_dropped_elsewhere_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review 1 major: integration drops line L in one file; the fix cuts the same L in another
    that the fork already held."""
    fork = hosted(root, {"tests/test_d.py": "def test_d():\n    assert run() == 1\n"})
    anchor = commit(root, {"tests/test_b.py": "def test_b():\n    assert other() == 1\n"})
    integration_moves(root, fork, {"tests/test_a.py": "def test_a():\n    assert run() == 2\n"},
                      merge=True)
    commit(root, {"tests/test_d.py": "def test_d():\n    pass\n"})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *round_2(anchor)])
    assert stop.value.code == 2
    assert "the fix cut an assertion (assert run() == 1)" in capsys.readouterr().err


def test_a_cut_in_a_conflict_resolution_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review 2 major: a merge commit's conflict resolution that drops an assertion is the fix's."""
    fork = hosted(root, {"tests/test_e.py": "def test_e():\n    assert e() == 1\n"
                         "    assert f() == 1\n"})
    anchor = commit(root, {"tests/test_e.py": "def test_e():\n    assert e() == 1  # pr\n"
                           "    assert f() == 1\n"})
    git = [*GIT, "-C", str(root)]
    subprocess.run([*git, "checkout", "-q", "-b", "integ", fork], check=True)
    integration(root, commit(root, {"tests/test_e.py": "def test_e():\n    assert e() == 2\n"
                                    "    assert f() == 1\n"}))
    subprocess.run([*git, "checkout", "-q", "-"], check=True)
    subprocess.run([*git, "merge", "-q", "integ"], check=False, capture_output=True)
    (root / "tests/test_e.py").write_text("def test_e():\n    assert e() == 2\n", "utf-8")
    subprocess.run([*git, "add", "tests/test_e.py"], check=True)
    subprocess.run([*git, "commit", "-q", "--no-edit"], check=True)
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *round_2(anchor)])
    assert stop.value.code == 2
    assert "the fix cut an assertion (assert f() == 1)" in capsys.readouterr().err


def test_an_uncommitted_cut_after_a_merge_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review 2 minor: the working tree is part of the fix."""
    fork = hosted(root)
    anchor = commit(root, {"tests/test_b.py": "def test_b():\n    assert other() == 1\n"})
    integration_moves(root, fork, {"tests/test_a.py": "def test_a():\n    assert run() == 2\n"},
                      merge=True)
    (root / "tests/test_a.py").write_text("def test_a():\n    pass\n", "utf-8")
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *round_2(anchor)])
    assert stop.value.code == 2
    assert "the fix cut an assertion (assert run() == 2)" in capsys.readouterr().err


def test_source_a_merge_brought_needs_no_test_but_the_fix_own_does(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review 2 minor: the needs-a-test check judges the fix's source, not a merge's."""
    fork = hosted(root)
    anchor = commit(root, {"tests/test_b.py": "def test_b():\n    assert other() == 1\n"})
    integration_moves(root, fork, {"src/a.py": "x = 3\n"}, merge=True)
    assert record.main(["x", "round", *round_2(anchor)]) == 0
    commit(root, {"src/b.py": "y = 1\n"})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *round_2(anchor)])
    assert stop.value.code == 2
    assert "source changed since" in capsys.readouterr().err


def test_a_cut_the_integration_branch_already_holds_is_still_refused(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review 3 major: the fix was pushed to the integration branch (a trunk push, a completed
    PR): the merged point holds the fix, so it is judged against the base itself."""
    hosted(root)
    anchor = commit(root, {"tests/test_b.py": "def test_b():\n    assert other() == 1\n"})
    integration(root, commit(root, {"tests/test_a.py": "def test_a():\n    pass\n"}))
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *round_2(anchor)])
    assert stop.value.code == 2
    assert "the fix cut an assertion (assert run() == 1)" in capsys.readouterr().err


def test_a_conflict_elsewhere_still_excuses_what_the_merge_brought(root: Path) -> None:
    """v0.4.29: the merge conflicted in another file; the integration branch's rewording of an
    assertion in a clean file is still no cut by the fix (0.4.28 fell back to the base for all)."""
    fork = hosted(root, {"tests/test_e.py": "def test_e():\n    assert e() == 1\n"})
    anchor = commit(root, {"tests/test_e.py": "def test_e():\n    assert e() == 1  # pr\n"})
    git = [*GIT, "-C", str(root)]
    subprocess.run([*git, "checkout", "-q", "-b", "integ", fork], check=True)
    integration(root, commit(root, {"tests/test_e.py": "def test_e():\n    assert e() == 2\n",
                                    "tests/test_a.py": "def test_a():\n    assert run() == 2\n"}))
    subprocess.run([*git, "checkout", "-q", "-"], check=True)
    subprocess.run([*git, "merge", "-q", "integ"], check=False, capture_output=True)
    (root / "tests/test_e.py").write_text("def test_e():\n    assert e() == 1  # pr\n"
                                          "    assert e() == 2\n", "utf-8")
    subprocess.run([*git, "add", "tests/test_e.py", "tests/test_a.py"], check=True)
    subprocess.run([*git, "commit", "-q", "--no-edit"], check=True)
    assert record.main(["x", "round", *round_2(anchor)]) == 0


def test_a_cut_in_a_renamed_conflicted_file_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """v0.4.29 review 1: the integration branch renamed the file the PR edited; the conflict is at
    the new path, and the base's copy (stage 2) is restored there, so the resolution's cut shows."""
    fork = hosted(root, {"tests/test_r.py": "def test_r():\n    assert r() == 1\n"
                         "    assert k() == 1\n"})
    anchor = commit(root, {"tests/test_r.py": "def test_r():\n    assert r() == 1  # pr\n"
                           "    assert k() == 1\n"})
    git = [*GIT, "-C", str(root)]
    subprocess.run([*git, "checkout", "-q", "-b", "integ", fork], check=True)
    subprocess.run([*git, "mv", "tests/test_r.py", "tests/test_s.py"], check=True)
    integration(root, commit(root, {"tests/test_s.py": "def test_r():\n    assert r() == 2\n"
                                    "    assert k() == 1\n"}))
    subprocess.run([*git, "checkout", "-q", "-"], check=True)
    subprocess.run([*git, "merge", "-q", "integ"], check=False, capture_output=True)
    (root / "tests/test_s.py").write_text("def test_r():\n    assert r() == 2\n", "utf-8")
    subprocess.run([*git, "add", "-A", "tests"], check=True)
    subprocess.run([*git, "commit", "-q", "--no-edit"], check=True)
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *round_2(anchor)])
    assert stop.value.code == 2
    assert "the fix cut an assertion (assert k() == 1)" in capsys.readouterr().err


def kept_our_side(root: Path, project: Path) -> str:
    """A hosted project at `project` (the repository top or a folder in it); the PR and the
    integration branch change the same assertion line, the PR merges and keeps its own side.
    Return the round's base."""
    (project / "dev-loop.yaml").write_text(
        "version: 1\npaths:\n  changes: work/log\n  archive: work/log/archive\n"
        'size:\n  production: ["src/**"]\n', encoding="utf-8")
    make(project, "x")
    lead = "" if project == root else f"{project.name}/"
    name = f"{lead}tests/test_e.py"
    fork = commit(root, {name: "def test_e():\n    assert e() == 1\n"})
    integration(root, fork)
    anchor = commit(root, {name: "def test_e():\n    assert e() == 1  # pr\n"})
    git = [*GIT, "-C", str(root)]
    subprocess.run([*git, "checkout", "-q", "-b", "integ", fork], check=True)
    integration(root, commit(root, {name: "def test_e():\n    assert e() == 2\n"}))
    subprocess.run([*git, "checkout", "-q", "-"], check=True)
    subprocess.run([*git, "merge", "-q", "integ"], check=False, capture_output=True)
    (root / name).write_text("def test_e():\n    assert e() == 1  # pr\n", "utf-8")
    subprocess.run([*git, "add", name], check=True)
    subprocess.run([*git, "commit", "-q", "--no-edit"], check=True)
    return anchor


def test_a_resolution_keeping_our_side_is_no_cut(root: Path) -> None:
    """Review 2: the conflicted file is judged against the base's copy, not the merge's markers
    (which hold the integration side's line, so a no-op restore would refuse this round)."""
    anchor = kept_our_side(root, root)
    assert record.main(["x", "round", *round_2(anchor)]) == 0


def test_a_project_in_a_repository_folder_restores_its_conflicted_files(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review 2 major: from a folder, merge-tree named paths from there and --index-info from the
    top, so the restore missed every conflicted file of a project in a repository folder."""
    project = root / "svc"
    project.mkdir()
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
    monkeypatch.chdir(project)
    anchor = kept_our_side(root, project)
    assert record.main(["x", "round", *round_2(anchor)]) == 0


PIN = 'def test_a():\n    assert (run().version, run().outcome) == ("{v}", "{o}")\n'


def test_a_moved_version_pin_is_no_cut(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """0.4.30: the check's version moved after a merge, so its pinning assertion moved with it
    ("v10" -> "v11"); the same assertion with another version literal is kept, not cut. A moved
    expected value beside it is still a cut."""
    folder = local(root, 'size:\n  production: ["src/**"]\n')
    base = commit(root, {"src/a.py": "x = 1\n", "tests/test_a.py": PIN.format(v="v10", o="red")})
    integration(root, base)
    ran(folder, 0, head=base)
    commit(root, {"tests/test_a.py": PIN.format(v="v11", o="red")})
    assert record.main(["x", "round", *FIXED]) == 0
    commit(root, {"tests/test_a.py": PIN.format(v="v12", o="clear")})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2
    assert 'the fix cut an assertion (assert (run().version, run().outcome) == ("v10", "red"' \
        in capsys.readouterr().err


def pinned(root: Path, text: str) -> Path:
    """A project whose integration ref and first reviewed head hold tests/test_a.py as `text`."""
    folder = local(root, 'size:\n  production: ["src/**"]\n')
    base = commit(root, {"src/a.py": "x = 1\n", "tests/test_a.py": text})
    integration(root, base)
    ran(folder, 0, head=base)
    return folder


def test_a_single_quoted_version_pin_moves_too(root: Path) -> None:
    pinned(root, "def test_a():\n    assert run().version == 'v3'\n")
    commit(root, {"tests/test_a.py": "def test_a():\n    assert run().version == 'v4'\n"})
    assert record.main(["x", "round", *FIXED]) == 0


def test_a_line_with_two_version_literals_is_compared_whole(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """0.4.30 review: masking both literals of `newer("v10", "v11")` hid a move to the always-true
    `newer("v11", "v11")`. A line with several version literals is compared as written."""
    pinned(root, 'def test_a():\n    assert not newer("v10", "v11")\n')
    commit(root, {"tests/test_a.py": 'def test_a():\n    assert not newer("v11", "v11")\n'})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2
    assert 'the fix cut an assertion (assert not newer("v10", "v11"))' in capsys.readouterr().err


def test_two_pinned_lines_folded_into_one_is_a_cut(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """0.4.30 review: one added line kept every removed line it masked to, so two cases folded
    into one passed. Each moved line needs its own added line."""
    pinned(root, 'def test_a():\n    assert migrate("v1") == "ok"\n    assert migrate("v2") == "ok"\n')
    commit(root, {"tests/test_a.py": 'def test_a():\n    assert migrate("v3") == "ok"\n'})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2
    assert "the fix cut an assertion (assert migrate(" in capsys.readouterr().err


def test_a_version_literal_cut_to_plain_text_is_a_cut(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """0.4.30 review 2: the mask was `"v"`, so `== "v10"` cut to `== "v"` matched it."""
    pinned(root, 'def test_a():\n    assert run().version == "v10"\n')
    commit(root, {"tests/test_a.py": 'def test_a():\n    assert run().version == "v"\n'})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2
    assert 'the fix cut an assertion (assert run().version == "v10")' in capsys.readouterr().err


def test_a_moved_file_dropping_a_pinned_case_is_a_cut(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """0.4.30 review 2: a line kept as written still counted toward a moved one, so moving the
    file (every line dropped and added again) and dropping one pinned case passed."""
    pinned(root, 'def test_a():\n    assert m("v1") == "ok"\n    assert m("v2") == "ok"\n')
    (root / "tests" / "test_a.py").unlink()
    commit(root, {"tests/test_b.py": 'def test_a():\n    assert m("v2") == "ok"\n'})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2
    assert 'the fix cut an assertion (assert m("v1") == "ok")' in capsys.readouterr().err


def test_a_toplevel_python_cannot_open_falls_back_to_the_root(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """0.4.31: a Cygwin git names its top as /cygdrive/...; Windows Python cannot run git there,
    and the merge-tree step crashed. The project root is used instead."""
    fork = hosted(root)
    anchor = commit(root, {"tests/test_b.py": "def test_b():\n    assert other() == 1\n"})
    integration_moves(root, fork, {"tests/test_a.py": "def test_a():\n    assert run() == 2\n"},
                      merge=True)
    real = round_guard._git

    def cygwin(where: Path, *args: str) -> subprocess.CompletedProcess[str]:
        if args == ("rev-parse", "--show-toplevel"):
            return subprocess.CompletedProcess(args, 0, "/cygdrive/nowhere/at/all\n", "")
        return real(where, *args)

    monkeypatch.setattr(round_guard, "_git", cygwin)
    assert record.main(["x", "round", *round_2(anchor)]) == 0


def moved(root: Path, before: str, after: str) -> int:
    """Record a round whose fix turned the one test line `before` into `after`; exit code."""
    pinned(root, f"def test_a():\n    {before}\n")
    commit(root, {"tests/test_a.py": f"def test_a():\n    {after}\n"})
    try:
        return record.main(["x", "round", *FIXED])
    except SystemExit as stop:
        return int(stop.code or 0)


@pytest.mark.parametrize(("before", "after"), [
    # 0.4.33: a headline set id and a bare revision move with the version they pin
    ('assert HEADLINE_VERSION == "h18"  # h18 (checks v11) came after',
     'assert HEADLINE_VERSION == "h19"  # h18 (checks v11) came after'),
    ("assert params.revision == 81", "assert params.revision == 83"),
    ("assert row.Revision == '7'", "assert row.Revision == '8'"),
    ('expect(view.version).toBe("h3")', 'expect(view.version).toBe("h4")'),
])
def test_a_named_version_or_revision_token_moves(root: Path, before: str, after: str) -> None:
    assert moved(root, before, after) == 0


@pytest.mark.parametrize(("before", "after"), [
    ("assert run() == 1", "assert run() == 2"),  # no version named: a moved value
    ("assert len(versions) == 3", "assert len(versions) == 2"),  # `versions` is no version
    ("assert version_between(3, 5)", "assert version_between(3, 3)"),  # two tokens: as written
    ('assert code == "h18"', 'assert code == "h19"'),  # an unnamed id: only "v<n>" moves there
    ("assert params.revision == 81", "assert params.revision >= 81"),  # the operator changed
    # 0.4.33 review: the name must be what the token is compared with, in the code
    ("assert run() == 1  # see version notes", "assert run() == 2  # see version notes"),
    ('assert run() == 1, "version"', 'assert run() == 2, "version"'),
    ("assert len(rows) == 5  # one per revision", "assert len(rows) == 0  # one per revision"),
    ('assert msg == f"revision 81 saved"', 'assert msg == f"revision 82 saved"'),
    ("assert unit.conversion == 1000", "assert unit.conversion == 1"),
    ("assert get_version(3) == CUR", "assert get_version(4) == CUR"),
    ('assert HEADLINE_VERSION == "h18"', "assert HEADLINE_VERSION == 18"),  # its form changed
    ('assert HEADLINE_VERSION == "h18"', 'assert HEADLINE_VERSION == "x18"'),
    # 0.4.33 review 2: a bound or an inequality pins no version, and may go vacuous
    ("assert params.revision >= 81", "assert params.revision >= 0"),
    ("assert params.revision != 81", "assert params.revision != 999"),
    ("assert 81 == params.revision", "assert 83 == params.revision"),
    ("assert params.revision is not 81", "assert params.revision is not 9"),
    # 0.4.33 review 3: a negated equality is `!=` spelled otherwise, and may go vacuous
    ("assert not params.revision == 81", "assert not params.revision == 999"),
    ("assert (params.revision == 81) is False", "assert (params.revision == 0) is False"),
    ("expect(!(view.version == 3)).toBe(true)", "expect(!(view.version == 4)).toBe(true)"),
    # 0.4.33 review 4: a named negator (assertFalse, not_, toBeFalsy) negates too
    ("self.assertFalse(params.revision == 81)", "self.assertFalse(params.revision == 999)"),
    ("assert operator.not_(params.revision == 81)",
     "assert operator.not_(params.revision == 999)"),
    ("expect(view.version == 3).toBeFalsy()", "expect(view.version == 4).toBeFalsy()"),
])
def test_any_other_number_change_is_still_a_cut(root: Path, before: str, after: str) -> None:
    assert moved(root, before, after) == 2  # noqa: PLR2004 - the refusal's exit code


def targeted(root: Path, folder: Path, base: str) -> None:
    """The local host's record of PR `PR` into `main`: the branch the guard asks the host for."""
    branch = subprocess.run(["git", "-C", str(root), "branch", "--show-current"], check=True,
                            capture_output=True, text=True).stdout.strip()
    record = {"kind": "pr", "id": PR, "branch": branch, "base": "main", "head": base}
    with (folder / "host.jsonl").open("a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")


def referred(root: Path, before: str, after: str, refs: str = '["VERSIONS[", "pinned("]',
             *, source: str | None = None, remote: str | None = "origin") -> int:
    """`moved` on a hosted project naming its pin references (D26): its round 2, the host's PR
    from `source` (default this branch; "" the host cannot say) into `main`, the remote listed
    unless None."""
    text = ("version: 1\npaths:\n  changes: work/log\n  archive: work/log/archive\n"
            f'size:\n  production: ["src/**"]\nreview:\n  pin_references: {refs}\n')
    (root / "dev-loop.yaml").write_text(text, encoding="utf-8")
    make(root, "x")
    base = commit(root, {"src/a.py": "x = 1\n", "dev-loop.yaml": text,
                         "tests/test_a.py": f"def test_a():\n    {before}\n"})
    integration(root, base)
    if remote:
        subprocess.run(["git", "-C", str(root), "remote", "add", remote, str(root)], check=True)
    commit(root, {"tests/test_a.py": f"def test_a():\n    {after}\n"})
    return as_host(root, round_2(base), source)


def as_host(root: Path, pairs: list[str], source: str | None = None) -> int:
    """`dl record x round`, the host naming this branch's PR (or `source`'s; "": none) into main."""
    branch = subprocess.run(["git", "-C", str(root), "branch", "--show-current"], check=True,
                            capture_output=True, text=True).stdout.strip()
    said = None if source == "" else {"sourceRefName": f"refs/heads/{source or branch}",
                                      "targetRefName": "refs/heads/main"}
    kept = pin_moves._host_pr  # noqa: SLF001 - the host call, stubbed
    pin_moves._host_pr = lambda pr, branch: (said, "" if said else "the host could not say")  # noqa: SLF001
    try:
        return record.main(["x", "round", *pairs])
    except SystemExit as stop:
        return int(stop.code or 0)
    finally:
        pin_moves._host_pr = kept  # noqa: SLF001

LITERAL = 'assert result.check_version == "v39"'
TABLE = 'assert result.check_version == VERSIONS["check-a"]'


def test_a_literal_turned_into_a_named_pin_reference_is_kept(root: Path) -> None:
    """0.4.34 (D26): a project whose rule is "tests read versions from the pin table" moves a
    literal there; with that table named in review.pin_references the line is kept."""
    assert referred(root, LITERAL, TABLE) == 0


def test_a_pin_reference_is_a_cut_where_the_project_names_none(root: Path) -> None:
    assert referred(root, LITERAL, TABLE, refs="[]") == 2  # noqa: PLR2004 - refused


@pytest.mark.parametrize("after", [
    'assert result.check_version == VERSIONS["s"] or True',  # vacuous
    'assert result.check_version != VERSIONS["s"]',  # the operator changed
    'assert result.outcome == VERSIONS["s"]',  # the rest of the line changed
    'assert result.check_version == CURRENT',  # no named reference
    'assert result.check_version == VERSIONS["s"] if ok else True',
    # 0.4.34 review 1: a reference anywhere but as the whole compared value
    'assert result.check_version == result.check_version, VERSIONS["s"]',
    'assert result.check_version == result.check_version  # VERSIONS["s"]',
    'assert result.check_version == "VERSIONS[s"',
    'assert result.check_version == (VERSIONS["s"], result.check_version)[1]',
    'assert result.check_version == VERSIONS["s"] * 0 + result.check_version',
    'assert result.check_version == VERSIONS["s"]; assert True',
    'assert result.check_version == pinned(result.check_version)',
    'assert result.check_version == VERSIONS[ANY_KEY]',
    'assert result.check_version == VERSIONS["s"] or result.check_version',
])
def test_any_other_replacement_is_still_a_cut(root: Path, after: str) -> None:
    assert referred(root, LITERAL, after) == 2  # noqa: PLR2004 - refused


def test_two_literals_into_one_reference_line_is_a_cut(root: Path) -> None:
    before = f"{LITERAL}\n    {LITERAL.replace('v39', 'v38')}"
    assert referred(root, before, TABLE) == 2  # noqa: PLR2004 - one line keeps one


@pytest.mark.parametrize("order", [0, 1])
def test_a_moved_pin_and_a_reference_take_an_added_line_each(root: Path, order: int) -> None:
    """0.4.34 review 1: two removed lines, one masked move and one reference, and a single added
    line that could stand for either: one is kept, the other cut, whichever comes first."""
    lines = ['assert x == VERSIONS["v39"]', 'assert x == "v39"']
    before = f"{lines[order]}\n    {lines[1 - order]}"
    assert referred(root, before, 'assert x == VERSIONS["v40"]') == 2  # noqa: PLR2004 - one cut


@pytest.mark.parametrize("held", [True, False])
def test_a_fix_cannot_name_its_own_pin_references(root: Path, held: bool) -> None:
    """0.4.34 review 1: the references come from the integration branch's config only, so a
    fix adding the setting in its own commit gains nothing from it, whether the integration
    branch has a config (`held`) or none."""
    folder = local(root, 'size:\n  production: ["src/**"]\n')
    first = {"src/a.py": "x = 1\n", "tests/test_a.py": f"def test_a():\n    {LITERAL}\n"}
    if held:
        first["dev-loop.yaml"] = (root / "dev-loop.yaml").read_text(encoding="utf-8")
    base = commit(root, first)
    integration(root, base)
    ran(folder, 0, head=base)
    targeted(root, folder, base)
    local_text = (root / "dev-loop.yaml").read_text(encoding="utf-8")
    commit(root, {"dev-loop.yaml": local_text + 'review:\n  pin_references: ["VERSIONS["]\n',
                  "tests/test_a.py": f"def test_a():\n    {TABLE}\n"})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2  # noqa: PLR2004 - refused


def test_a_fix_retargeting_its_integration_branch_gains_no_references(root: Path) -> None:
    """0.4.34 review 2: the integration branch is named in the config the fix controls; a fix
    that renames it to a branch of its own holding pin_references gains nothing: a fix touching
    the project config is judged with no references."""
    folder = local(root, 'size:\n  production: ["src/**"]\n')
    text = (root / "dev-loop.yaml").read_text(encoding="utf-8")
    base = commit(root, {"src/a.py": "x = 1\n", "dev-loop.yaml": text,
                         "tests/test_a.py": f"def test_a():\n    {LITERAL}\n"})
    integration(root, base)
    ran(folder, 0, head=base)
    targeted(root, folder, base)
    own = text + 'branches:\n  integration: pr\nreview:\n  pin_references: ["VERSIONS["]\n'
    fix = commit(root, {"dev-loop.yaml": own, "tests/test_a.py": f"def test_a():\n    {TABLE}\n"})
    subprocess.run(["git", "-C", str(root), "update-ref", "refs/remotes/origin/pr", fix],
                   check=True)
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2  # noqa: PLR2004 - refused


@pytest.mark.parametrize("after", [
    'assert result.check_version == VERSIONS["s")',  # the wrong closing bracket
    'assert result.check_version == a.b.VERSIONS["s"]',  # a chain, not one module prefix
])
def test_a_stand_in_closes_its_own_bracket_after_one_prefix(root: Path, after: str) -> None:
    assert referred(root, LITERAL, after) == 2  # noqa: PLR2004 - refused


def test_a_module_prefixed_stand_in_is_kept(root: Path) -> None:
    assert referred(root, LITERAL, 'assert result.check_version == pins.VERSIONS["s"]') == 0


def test_a_retarget_in_an_earlier_fix_round_gains_no_references(root: Path) -> None:
    """0.4.34 review 3: one fix round renames the integration branch to one of its own holding
    pin_references, the next round cuts. The config differs from the first reviewed head's, so
    the round is judged with no references."""
    folder = local(root, 'size:\n  production: ["src/**"]\n')
    text = (root / "dev-loop.yaml").read_text(encoding="utf-8")
    base = commit(root, {"src/a.py": "x = 1\n", "dev-loop.yaml": text,
                         "tests/test_a.py": f"def test_a():\n    {LITERAL}\n"})
    integration(root, base)
    ran(folder, 0, head=base)
    targeted(root, folder, base)
    own = text + 'branches:\n  integration: pr\nreview:\n  pin_references: ["VERSIONS["]\n'
    retarget = commit(root, {"dev-loop.yaml": own})
    subprocess.run(["git", "-C", str(root), "update-ref", "refs/remotes/origin/pr", retarget],
                   check=True)
    ran(folder, 0, head=retarget)  # the earlier round, clean
    commit(root, {"tests/test_a.py": f"def test_a():\n    {TABLE}\n"})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2  # noqa: PLR2004 - refused


def test_a_local_branch_shadowing_the_integration_ref_is_not_read(root: Path) -> None:
    """0.4.34 review 3: a local branch named `origin/main` resolved before the remote ref."""
    folder = local(root, 'size:\n  production: ["src/**"]\n')
    text = (root / "dev-loop.yaml").read_text(encoding="utf-8")
    base = commit(root, {"src/a.py": "x = 1\n", "dev-loop.yaml": text,
                         "tests/test_a.py": f"def test_a():\n    {LITERAL}\n"})
    integration(root, base)
    ran(folder, 0, head=base)
    targeted(root, folder, base)
    granting = commit(root, {"dev-loop.yaml": text + 'review:\n  pin_references: ["VERSIONS["]\n'})
    subprocess.run(["git", "-C", str(root), "branch", "origin/main", granting], check=True)
    subprocess.run(["git", "-C", str(root), "reset", "-q", "--hard", base], check=True)
    commit(root, {"tests/test_a.py": f"def test_a():\n    {TABLE}\n"})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2  # noqa: PLR2004 - refused


def test_a_reference_with_no_opening_bracket_is_ignored(root: Path) -> None:
    after = 'assert result.check_version == VERSIONS"s"'
    assert referred(root, LITERAL, after, refs='["VERSIONS"]') == 2  # noqa: PLR2004 - refused


def test_a_reference_is_read_only_when_the_host_names_the_target(root: Path) -> None:
    """0.4.34 review 4: on a host with no review-run records the PR's config cannot be trusted to
    name the integration branch; the host's own target is read, and with none, nothing."""
    assert referred(root, LITERAL, TABLE, source="") == 2  # noqa: PLR2004 - refused


def test_the_local_host_reads_no_references(root: Path) -> None:
    """0.4.34 review 5: the local host's PR records are in the tree the PR writes."""
    folder = local(root, 'size:\n  production: ["src/**"]\n'
                   'review:\n  pin_references: ["VERSIONS["]\n')
    text = (root / "dev-loop.yaml").read_text(encoding="utf-8")
    base = commit(root, {"src/a.py": "x = 1\n", "dev-loop.yaml": text,
                         "tests/test_a.py": f"def test_a():\n    {LITERAL}\n"})
    integration(root, base)
    ran(folder, 0, head=base)
    targeted(root, folder, base)
    commit(root, {"tests/test_a.py": f"def test_a():\n    {TABLE}\n"})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *FIXED])
    assert stop.value.code == 2  # noqa: PLR2004 - refused


def test_a_remote_git_does_not_list_reads_no_references(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """0.4.34 review 5: `branches.remote: origin/pwn` named a ref the PR pushed."""
    assert referred(root, LITERAL, TABLE, remote=None) == 2  # noqa: PLR2004 - refused
    assert "review.pin_references not read: remote 'origin' is not one git lists" \
        in capsys.readouterr().err


def test_another_branchs_pr_reads_no_references(root: Path) -> None:
    """0.4.34 review 5: a `pr=` naming another PR, whose target the author pushed."""
    assert referred(root, LITERAL, TABLE, source="someone-else") == 2  # noqa: PLR2004 - refused


def test_a_hosted_retarget_in_an_earlier_round_gains_no_references(root: Path) -> None:
    """0.4.34 review 4: no review-run records on a hosted project, so no first reviewed head; a
    config retarget in an earlier round, then a cut. The config is not the target's at the fork."""
    text = ("version: 1\npaths:\n  changes: work/log\n  archive: work/log/archive\n"
            'size:\n  production: ["src/**"]\n')
    (root / "dev-loop.yaml").write_text(text, encoding="utf-8")
    make(root, "x")
    base = commit(root, {"src/a.py": "x = 1\n", "dev-loop.yaml": text,
                         "tests/test_a.py": f"def test_a():\n    {LITERAL}\n"})
    integration(root, base)
    subprocess.run(["git", "-C", str(root), "remote", "add", "origin", str(root)], check=True)
    own = text + 'branches:\n  integration: pr\nreview:\n  pin_references: ["VERSIONS["]\n'
    retarget = commit(root, {"dev-loop.yaml": own})
    subprocess.run(["git", "-C", str(root), "update-ref", "refs/remotes/origin/pr", retarget],
                   check=True)
    commit(root, {"tests/test_a.py": f"def test_a():\n    {TABLE}\n"})
    assert as_host(root, round_2(retarget)) == 2  # noqa: PLR2004 - refused


class Host:
    """A host adapter stand-in: `open_pr` is its open PR for any branch."""

    def __init__(self, open_pr: str | None) -> None:
        self.open_pr = open_pr

    def pr_for_branch(self, branch: str) -> str | None:
        return self.open_pr

    def pr_get(self, pr: str) -> dict[str, str]:
        return {"sourceRefName": "refs/heads/b", "targetRefName": "refs/heads/main"}


@pytest.mark.parametrize("open_pr", [None, "9"])
def test_a_pr_that_is_not_the_branchs_open_pr_is_not_asked(
    monkeypatch: pytest.MonkeyPatch, open_pr: str | None
) -> None:
    """0.4.34 review 6: `pr=` naming a closed PR, or another fork's from a same-named branch, read
    that PR's target. Only the host's open PR for this branch is read."""
    import dev_loop.hosts as hosts  # noqa: PLC0415

    monkeypatch.setattr(hosts, "adapter", lambda: Host(open_pr))
    found, why = pin_moves._host_pr("7", "b")  # noqa: SLF001
    assert found is None and "pr 7 is not the host's open PR for b" in why
    monkeypatch.setattr(hosts, "adapter", lambda: Host("7"))
    assert pin_moves._host_pr("7", "b")[0] == {"sourceRefName": "refs/heads/b",  # noqa: SLF001
                                               "targetRefName": "refs/heads/main"}


def test_a_config_changed_in_an_earlier_round_reads_none_even_where_the_target_names_them(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """0.4.34 review 6: the target's config names references and the host names the real target,
    but an earlier round changed the config (`host.repo`): only the byte check refuses."""
    text = ("version: 1\npaths:\n  changes: work/log\n  archive: work/log/archive\n"
            'size:\n  production: ["src/**"]\nreview:\n  pin_references: ["VERSIONS["]\n')
    (root / "dev-loop.yaml").write_text(text, encoding="utf-8")
    make(root, "x")
    base = commit(root, {"src/a.py": "x = 1\n", "dev-loop.yaml": text,
                         "tests/test_a.py": f"def test_a():\n    {LITERAL}\n"})
    integration(root, base)
    subprocess.run(["git", "-C", str(root), "remote", "add", "origin", str(root)], check=True)
    earlier = commit(root, {"dev-loop.yaml": text + "host:\n  repo: elsewhere\n"})
    commit(root, {"tests/test_a.py": f"def test_a():\n    {TABLE}\n"})
    assert as_host(root, round_2(earlier)) == 2  # noqa: PLR2004 - refused
    assert "the config is not the target branch's at the fork" in capsys.readouterr().err


@pytest.mark.parametrize(("open_pr", "said"), [
    ("9", f"pr {PR} is not the host's open PR for"),
    (RuntimeError("token expired"), "the host could not say (RuntimeError: token expired)"),
])
def test_the_note_names_why_the_host_was_not_trusted(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    open_pr: object, said: str,
) -> None:
    """0.4.34 review 7: the host's own reason reaches stderr, not a generic line."""
    import dev_loop.hosts as hosts  # noqa: PLC0415

    def host() -> Host:
        if isinstance(open_pr, Exception):
            raise open_pr
        return Host(str(open_pr))

    monkeypatch.setattr(hosts, "adapter", host)
    text = ("version: 1\npaths:\n  changes: work/log\n  archive: work/log/archive\n"
            'size:\n  production: ["src/**"]\nreview:\n  pin_references: ["VERSIONS["]\n')
    (root / "dev-loop.yaml").write_text(text, encoding="utf-8")
    make(root, "x")
    base = commit(root, {"src/a.py": "x = 1\n", "dev-loop.yaml": text,
                         "tests/test_a.py": f"def test_a():\n    {LITERAL}\n"})
    integration(root, base)
    subprocess.run(["git", "-C", str(root), "remote", "add", "origin", str(root)], check=True)
    commit(root, {"tests/test_a.py": f"def test_a():\n    {TABLE}\n"})
    with pytest.raises(SystemExit) as stop:
        record.main(["x", "round", *round_2(base)])
    assert stop.value.code == 2  # noqa: PLR2004 - refused
    assert said in capsys.readouterr().err
