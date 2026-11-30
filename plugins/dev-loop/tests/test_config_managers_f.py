"""v0.4.25 F6 and F10: a `managers` mapping keeps its emails, in memory and on a settings write.

F10: the host identity a task carries is an email on one host and a name on another; a mapping
`{<name>: {email: <addr>}}` loaded to its names alone, so no mapping-shaped config ever matched a
manager. Loaded keeps each manager's email beside the names; is_manager matches either.
F6: adding a manager in the settings pane rewrote the mapping as a list and dropped every existing
entry's email and kind; now the mapping shape stays and a new name gets an empty entry.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from dev_loop import config, config_write
from dev_loop.tasks import agent_tasks
from test_neutral import check

MAPPING = ("managers:\n  someone: {email: noreply@Example.org, kind: person}\n"
           "  other: {kind: bot}\n")


def project(root: Path, text: str, monkeypatch: pytest.MonkeyPatch) -> Path:
    (root / "dev-loop.yaml").write_text("version: 1\n" + text, "utf-8")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(root))
    return root


@pytest.mark.parametrize("who", ["noreply@example.org", "someone", "SOMEONE", "other"])
def test_a_mapping_manager_is_matched_by_name_or_email(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, who: str) -> None:
    project(tmp_path, MAPPING, monkeypatch)
    assert agent_tasks.is_manager({"uniqueName": who})
    assert not agent_tasks.is_manager({"uniqueName": "noreply@other.example.org"})
    assert not agent_tasks.is_manager({"uniqueName": ""})  # an entry with no email is no wildcard


def test_a_list_of_names_is_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project(tmp_path, "managers: [Someone]\n", monkeypatch)
    assert agent_tasks.is_manager({"uniqueName": "someone"})
    assert not agent_tasks.is_manager({"uniqueName": "noreply@example.org"})
    found = config.load(tmp_path)
    assert (found.values["managers"], found.emails) == (["Someone"], {})


def test_adding_a_manager_keeps_the_mapping_and_its_fields(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project(tmp_path, MAPPING, monkeypatch)
    config_write.write(tmp_path, {"managers": ["someone", "other", "third"]})
    held = yaml.safe_load((tmp_path / "dev-loop.yaml").read_text("utf-8"))["managers"]
    assert held == {"someone": {"email": "noreply@Example.org", "kind": "person"},
                    "other": {"kind": "bot"}, "third": {}}
    config_write.write(tmp_path, {"managers": ["other"]})  # a removed name leaves the mapping
    held = yaml.safe_load((tmp_path / "dev-loop.yaml").read_text("utf-8"))["managers"]
    assert held == {"other": {"kind": "bot"}}
    assert config.load(tmp_path).error is None


def test_the_file_is_neutral() -> None:
    assert check([Path(__file__)]) == []
