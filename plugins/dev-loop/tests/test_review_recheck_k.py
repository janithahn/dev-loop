"""v0.4.25 part K (K1): no unchecked jq in the finding path.

The matched findings are listed to a file first and that step is checked; each finding's fields
come from ONE checked jq call; an empty crid is a failure; a thread's status, the reopen reads, the
fast-track keep check and the auto-resolve list are checked. Every failure: the round is
incomplete (exit 1), nothing is auto-resolved (DECISIONS D19).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_pr_review import Case, crid, review, thread
from test_review_recheck_g import FAST, FIX, earlier, finding, reply, statuses
from test_review_recheck_j import COUNTED, forced

EMPTY_CRID = r"cat >/dev/null; printf 'a.py\0 12\0major\0m\0\0\0false\0false\0'; return 0"
STEPS = {  # the jq step (a piece of its arguments), which call of it fails, and how
    "the findings list fails": ("-c .[]", 2, "return 5"),
    "a finding's fields fail": ("u0000", 1, "return 5"),
    "a finding's crid is empty": ("u0000", 1, EMPTY_CRID),
    "a thread's status fails": (".status) // ", 1, "return 5"),
}


def forced_glob(pattern: str) -> tuple[tuple[str, str], ...]:
    """forced(), but `pattern` is a raw bash glob on the jq arguments (for `$` and `"` in them)."""
    env = forced("", 1, "return 5")
    script = Path(env[0][1])
    script.write_text(COUNTED.format(match="", nth=1, act="return 5")
                      .replace('*""*)', f"{pattern})"), "utf-8")
    return env


def fast(**more: object) -> Case:
    return Case(base="HEAD~1", fix=FIX, review_keys=FAST, **more)  # type: ignore[arg-type]


@pytest.mark.parametrize("step", STEPS)
def test_a_failed_read_of_a_finding_resolves_nothing(step: str) -> None:
    case = fast(threads=(earlier(16, 10),), env=forced(*STEPS[step]))
    code, err, posted, _ = review(reply(finding(12)), case)
    assert code != 0, err
    assert statuses(posted, 16) == [], posted
    assert "auto-resolve SKIPPED" in err, err


def test_the_round_without_a_forced_failure_is_green() -> None:  # the cases above are not noise
    code, err, posted, _ = review(reply(finding(12)), fast(threads=(earlier(16, 10),)))
    assert code == 0, err
    assert statuses(posted, 16) == [], posted  # the finding at 12 is thread 16's re-file


def test_a_failed_keep_check_fails_the_round() -> None:
    new = finding(3, file="pkg/b.py", **{"class": "security"})  # claims no thread: checked
    case = fast(threads=(earlier(16, 10),), env=forced_glob(
        """*'.severity != "minor"'*"""))
    code, err, posted, _ = review(reply(new), case)
    assert code != 0, err
    assert statuses(posted, 16) == [], posted


def test_a_failed_auto_resolve_list_fails_the_round() -> None:
    case = fast(threads=(earlier(16, 10),), env=forced_glob(
        """*'select(.status=="active") | "'*"""))
    code, err, posted, _ = review(reply(), case)
    assert code != 0, err
    assert statuses(posted, 16) == [], posted


def ours_fixed() -> dict[str, object]:
    """A thread we resolved earlier, on the finding at line 12 of the fix commit."""
    found = thread(20, f"\U0001f7e0 **major** — old.\n\n`crid:{crid('a.py|v12 = 12')}`")
    found["status"] = "fixed"
    marker = {"content": "✅ No longer flagged by Claude — resolved."}
    found["comments"].append(marker)  # type: ignore[union-attr]
    return found


@pytest.mark.parametrize("match", ['*"| .auto] | any"', '*"| .id"'])
def test_a_failed_reopen_read_fails_the_round(match: str) -> None:
    case = fast(threads=(earlier(16, 10), ours_fixed()), env=forced_glob(match))
    code, err, posted, _ = review(reply(finding(12)), case)
    assert code != 0, err
    assert statuses(posted, 16) == [], posted


def test_a_regression_without_a_forced_failure_reopens_the_thread() -> None:
    code, err, posted, _ = review(reply(finding(12)), fast(threads=(earlier(16, 10), ours_fixed())))
    assert code == 0, err
    assert statuses(posted, 20) != [], posted  # reopened


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
