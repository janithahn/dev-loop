"""v0.4.25 part A1: `managers` reads as a list of names or a mapping of name -> {email, kind}.

A project file written by an earlier plugin held `managers: {<name>: {email, kind}}`; the strict
schema refused it and every reader fell back to the defaults. Both shapes load to one internal
form, the list of names; the writers keep the shape the file has.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from dev_loop import config, config_set, config_write
from test_neutral import check

PLUGIN = Path(__file__).resolve().parents[1]
MAPPING = ("managers:\n  someone: {email: noreply@example.org, kind: person}\n"
           "  other: {kind: bot}\n  third:\n")
LISTED = "managers: [someone, other, third]\n"


def loaded(root: Path, text: str) -> config.Loaded:
    (root / "dev-loop.yaml").write_text("version: 1\n" + text, "utf-8")
    return config.load(root)


@pytest.mark.parametrize("text", [MAPPING, LISTED])
def test_both_shapes_load_to_the_same_names(tmp_path: Path, text: str) -> None:
    found = loaded(tmp_path, text)
    assert found.error is None
    assert found.values["managers"] == ["someone", "other", "third"]


@pytest.mark.parametrize(("text", "where"), [
    ("managers: {someone: {phone: '1'}}\n", "managers.someone.phone"),
    ("managers: {someone: {email: 3}}\n", "managers.someone.email"),
    ("managers: {someone: [a]}\n", "managers.someone"),
    ("managers: {'': {}}\n", "managers"),
    ("managers: 'someone'\n", "managers"),
])
def test_a_bad_manager_is_refused_naming_its_key(tmp_path: Path, text: str, where: str) -> None:
    assert (loaded(tmp_path, text).error or "").startswith(f"dev-loop.yaml: ValueError: {where}:")


def test_the_settings_writer_keeps_the_mapping(tmp_path: Path) -> None:
    loaded(tmp_path, MAPPING)
    config_write.write(tmp_path, {"size.advise": 90})
    held = yaml.safe_load((tmp_path / "dev-loop.yaml").read_text("utf-8"))
    assert held["managers"] == yaml.safe_load(MAPPING)["managers"]
    assert held["size"] == {"advise": 90}


def test_config_set_edits_a_file_with_the_mapping(tmp_path: Path) -> None:
    loaded(tmp_path, MAPPING)
    config_set.set_key(tmp_path, "size.advise", "90")
    assert config.load(tmp_path).values["size"]["advise"] == 90


def test_the_init_template_documents_one_shape() -> None:
    text = (PLUGIN / "templates" / "dev-loop.yaml").read_text("utf-8")
    assert "\nmanagers: []" in text
    assert yaml.safe_load(text)["managers"] == []


def test_new_files_are_neutral() -> None:
    assert check([PLUGIN / "tests" / "test_config_managers.py"]) == []
