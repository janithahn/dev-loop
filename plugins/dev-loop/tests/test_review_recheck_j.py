"""v0.4.25 part J (J4, J5): every jq step in the finding path fails closed; ties are deterministic.

J4: a pass's `.findings` extraction that fails, or gives an empty or null result, makes the round
incomplete (exit 1, nothing resolved), the same for both passes; so does a failed merge or
per-finding step. J5: two findings sharing crid and message but not rule or class give the same
round in any order (`$f|tojson` is the last sort key).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from test_neutral import check
from test_pr_review import Case, review
from test_review_recheck_g import FAST, FIX, earlier, finding, reply, statuses

COUNTED = """jq() {{
  case "$*" in *"{match}"*)
    n=$(( $(cat "$JQ_COUNT" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$JQ_COUNT"
    [ "$n" = {nth} ] && {{ {act}; }};;
  esac
  command jq "$@"
}}
"""
STEPS = {  # the jq step, which call of it fails, and how
    "pass A fails": ("-c .findings", 1, "return 5"),
    "pass B fails": ("-c .findings", 2, "return 5"),
    "pass B empty": ("-c .findings", 2, "cat >/dev/null; return 0"),
    "pass B null": ("-c .findings", 2, "cat >/dev/null; echo null; return 0"),
    "merge fails": ("--slurpfile", 1, "return 5"),
    "per finding fails": ("--argjson l", 1, "return 5"),
}


def forced(match: str, nth: int, act: str) -> tuple[tuple[str, str], ...]:
    """A BASH_ENV whose jq misbehaves on the `nth` call matching `match`, and its counter."""
    folder = Path(tempfile.mkdtemp())
    (folder / "env.sh").write_text(COUNTED.format(match=match, nth=nth, act=act), "utf-8")
    return (("BASH_ENV", str(folder / "env.sh")), ("JQ_COUNT", str(folder / "count")))


@pytest.mark.parametrize("step", STEPS)
def test_a_failed_jq_step_fails_the_round_and_resolves_nothing(step: str) -> None:
    case = Case(threads=(earlier(16, 10),), env=forced(*STEPS[step]))
    code, err, posted, _ = review(reply(finding(3)), case)
    assert code != 0, err
    assert statuses(posted, 16) == [], posted
    assert "auto-resolve SKIPPED" in err, err


def round_posts(found: list[dict[str, object]]) -> list[str]:
    case = Case(base="HEAD~1", fix=FIX, threads=(earlier(16, 10),), review_keys=FAST)
    code, err, posted, _ = review(reply(*found), case)
    assert code == 0, err
    return sorted(line for line in posted.splitlines()
                  if line.startswith(("thread-post\t", "thread-status\t")))


def test_one_crid_and_message_but_two_classes_give_one_round_in_any_order() -> None:
    one = finding(12, **{"class": "security"}, message="same at 12.")
    two = finding(12, **{"class": "style"}, rule="slug-b", message="same at 12.")
    assert round_posts([one, two]) == round_posts([two, one])


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
