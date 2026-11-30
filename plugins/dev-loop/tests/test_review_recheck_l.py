"""v0.4.25 part L (L1, L4): the last unchecked reads in the finding path.

L1: `with_crids` reads a finding's file, line and rule in ONE checked jq call; a failure fails the
round (exit 1) with nothing resolved, never a crid built from an empty read. L4: a NUL in a
finding's message is stripped, never a wrong field count (DECISIONS D20).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_neutral import check
from test_pr_review import Case, crid, review, thread
from test_review_recheck_g import FAST, FIX, earlier, finding, reply, statuses
from test_review_recheck_k import forced_glob

READS = {  # a glob on the jq arguments: the call that reads the finding's line, or its rule
    "the line read fails": """*'-r .line // 1'|*'(.line // 1), (.rule'*""",
    "the rule read fails": """*'.rule // "general"'*""",
}


def open_at_12() -> dict[str, object]:
    """An active thread on the finding at line 12 of the fix commit."""
    return thread(20, f"\U0001f7e0 **major** — old.\n\n`crid:{crid('a.py|v12 = 12')}`")


@pytest.mark.parametrize("keys", ["", FAST], ids=["normal", "fast-track"])
@pytest.mark.parametrize("read", READS)
def test_a_failed_crid_read_fails_the_round_and_resolves_nothing(read: str, keys: str) -> None:
    case = Case(base="HEAD~1", fix=FIX, threads=(open_at_12(),), review_keys=keys,
                env=forced_glob(READS[read]))
    code, err, posted, _ = review(reply(finding(12)), case)
    assert code != 0, err
    assert statuses(posted, 20) == [], posted
    assert "still wrong at 12." not in posted, posted  # no duplicate at line 1


@pytest.mark.parametrize("keys", ["", FAST], ids=["normal", "fast-track"])
def test_the_round_without_a_forced_failure_keeps_the_thread(keys: str) -> None:
    case = Case(base="HEAD~1", fix=FIX, threads=(open_at_12(),), review_keys=keys)
    code, err, posted, _ = review(reply(finding(12)), case)
    assert code == 0, err
    assert statuses(posted, 20) == [] and "still wrong at 12." not in posted, posted


def test_a_nul_in_a_message_is_stripped_and_the_round_passes() -> None:
    case = Case(base="HEAD~1", fix=FIX, threads=(earlier(16, 10),))
    code, err, posted, _ = review(reply(finding(30, message="nul\u0000here.")), case)
    assert code == 0, err
    assert "nulhere." in posted, posted


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
