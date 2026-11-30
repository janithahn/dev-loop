"""v0.4.25 E1: a P-1 timing over its bound on a dev host but under it on a fast CI runner is a
non-strict xfail: a strict one XPASSed on the runner (median 0.13 s) and failed the run. The
150 ms limit itself is unchanged; only the mark's strictness is.

Run: python -m pytest plugins/dev-loop/tests/acceptance/test_p1_marks.py -q
"""

from __future__ import annotations

from test_batch14 import P1_SLOW, p1_params


def slow_marks() -> dict[str, object]:
    found = {}
    for param in p1_params(pretool_only=True):
        for mark in param.marks:
            if mark.name == "xfail":
                found[param.id.split(":", 1)[1]] = mark
    return found


def test_every_slow_hook_is_marked() -> None:
    assert set(slow_marks()) == set(P1_SLOW)


def test_a_slow_hook_passing_on_a_fast_machine_fails_nothing() -> None:
    for key, mark in slow_marks().items():
        assert mark.kwargs.get("strict") is False, key
