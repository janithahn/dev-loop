"""v0.4.25 part A5: the Settings writer checks every agent file before it writes anything.

`config_write.write` rewrote the agent files before dev-loop.yaml; a refusal or an OSError after
the first write left them out of step. It now makes every agent text first, writes dev-loop.yaml,
then the agent texts: the order `dl config set` has had since 0.4.24, through the same helper.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from dev_loop import config_write
from dev_loop.dashboard import store
from test_config_set_in_place import BARE, GOOD, TEMPLATE, agents, root  # noqa: F401 - a fixture
from test_neutral import check

PLUGIN = Path(__file__).resolve().parents[1]
MODEL = "roles.planner.model"


@pytest.mark.parametrize("texts", [{"planner": BARE}, {"planner": GOOD, "helper": BARE}])
def test_an_agent_file_with_no_model_line_is_refused_with_nothing_written(
        root: Path, texts: dict[str, str]) -> None:  # noqa: F811
    files = agents(root, texts)
    before = (root / "dev-loop.yaml").read_bytes()
    with pytest.raises(ValueError, match="no model: line"):
        config_write.write(root, {MODEL: "claude-sonnet-5-5"})
    assert (root / "dev-loop.yaml").read_bytes() == before
    assert {path: path.read_text("utf-8") for path in files} == files


def test_a_config_write_that_fails_retargets_no_agent(
        root: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    files = agents(root, {"planner": GOOD})
    real = store.write_durable

    def failing(path: Path, text: str, guard: object = None) -> None:
        if path.name == "dev-loop.yaml":
            raise PermissionError(13, "denied")
        real(path, text, guard)  # type: ignore[arg-type]

    monkeypatch.setattr(store, "write_durable", failing)
    with pytest.raises(PermissionError):
        config_write.write(root, {MODEL: "claude-sonnet-5-5"})
    assert {path: path.read_text("utf-8") for path in files} == files


def test_a_good_write_sets_the_config_and_the_agent(root: Path) -> None:  # noqa: F811
    [agent] = agents(root, {"planner": GOOD})
    config_write.write(root, {MODEL: "claude-sonnet-5-5"})
    held = yaml.safe_load((root / "dev-loop.yaml").read_text("utf-8"))
    assert held["roles"]["planner"]["model"] == "claude-sonnet-5-5"
    assert "model: claude-sonnet-5-5\n" in agent.read_text("utf-8")


def test_new_files_are_neutral() -> None:
    assert check([PLUGIN / "tests" / "test_config_write_order.py"]) == []
