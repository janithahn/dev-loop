"""v0.4.25 part G (G3): every host adapter posts a thread with an empty `file` on the PR itself.

pr-review.sh sends `file: ""` for a finding off the PR's diff (a synthesised spec major outside the
hunks); `dl host thread-post` passes it through, and no adapter may anchor it at a file line.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from test_host_ado import SEEN, _helper, host  # noqa: F401 - the fixture
from test_host_github import _log, gh  # noqa: F401 - the fixture
from test_host_local import BRANCH, repo  # noqa: F401 - the fixture
from test_neutral import check

from dev_loop.hosts import cli, local

OFF_DIFF = {"file": "", "line": 40, "text": "**major** — S2 ticked failed.\n\n`crid:ab12cd`"}


def post(monkeypatch: pytest.MonkeyPatch, pr: object) -> int:
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"pr": pr, **OFF_DIFF})))
    return cli.main(["thread-post", "--json"])


def test_ado_posts_an_empty_file_thread_without_a_file_context(
        host: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    _helper(host, monkeypatch, "a-token")
    assert post(monkeypatch, 42) == 0
    (sent,) = [s for s in SEEN if s["m"] == "POST" and "/threads" in s["p"]]
    assert "threadContext" not in json.loads(sent["b"])


def test_github_posts_an_empty_file_thread_as_a_pr_comment(
        gh: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    assert post(monkeypatch, 42) == 0
    call = _log(gh)[-1]
    assert call["argv"][1].endswith("issues/42/comments")
    assert "path" not in json.loads(call["stdin"])


def test_local_posts_an_empty_file_thread_with_no_anchor(
        repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    pr = local.pr_create(BRANCH, "main", "t", "b")
    assert post(monkeypatch, pr) == 0
    (thread,) = local.threads(pr)
    assert "threadContext" not in thread


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
