"""v0.4.24 part D: `dl config set` edits the one key in place and leaves no .bak in the repository.

A Windows field run of `dl config set size.advise 120` rewrote dev-loop.yaml down to the keys that
differ from the defaults (its header, comments, `version`, `host.provider`, `token_env`, branches
and paths gone) and left an untracked dev-loop.yaml.bak. Every other line, comment and the order
stay; the file is replaced whole through a temp file, nothing beside it is left.
Run: python -m pytest test_config_set_in_place.py -q (from the plugin's tests folder).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from dev_loop import config, config_set
from test_neutral import check

PLUGIN = Path(__file__).resolve().parents[1]
TEMPLATE = (PLUGIN / "templates" / "dev-loop.yaml").read_text("utf-8")


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
    (tmp_path / "dev-loop.yaml").write_text(TEMPLATE, "utf-8")
    return tmp_path


def text(root: Path) -> str:
    return (root / "dev-loop.yaml").read_text("utf-8")


def only_the_file(root: Path) -> None:
    assert sorted(path.name for path in root.iterdir()) == ["dev-loop.yaml"]


def test_a_key_under_an_absent_section_is_added_and_nothing_else_moves(root: Path) -> None:
    assert config.main(["set", "size.advise", "120"]) == 0
    assert text(root) == TEMPLATE + "size:\n  advise: 120\n"
    only_the_file(root)
    assert config.load(root).get("size.advise") == 120  # noqa: PLR2004


def test_an_existing_key_keeps_its_inline_comment(root: Path) -> None:
    assert config.main(["set", "host.org", "example-org"]) == 0
    before, after = TEMPLATE.splitlines(), text(root).splitlines()
    changed = [(old, new) for old, new in zip(before, after, strict=True) if old != new]
    assert changed == [("  org: null            # your organisation",
                        "  org: example-org            # your organisation")]
    only_the_file(root)


def test_a_key_absent_from_its_present_section_joins_that_section(root: Path) -> None:
    assert config.main(["set", "host.pr_footer", "Made by the loop"]) == 0
    after = text(root)
    assert "  token_env: DEV_LOOP_HOST_TOKEN\n  pr_footer: Made by the loop\nbranches:\n" in after
    assert yaml.safe_load(after) == yaml.safe_load(TEMPLATE) | {
        "host": yaml.safe_load(TEMPLATE)["host"] | {"pr_footer": "Made by the loop"}}


def test_a_list_and_a_block_value_are_replaced_whole(root: Path) -> None:
    block = TEMPLATE.replace("  protected: []\n", "  protected:   # kept\n    - one\n    - two\n")
    (root / "dev-loop.yaml").write_text(block, "utf-8")
    assert config.main(["set", "branches.protected", "[three, four]"]) == 0
    kept = "  protected: [three, four]   # kept\n"
    assert text(root) == TEMPLATE.replace("  protected: []\n", kept)
    assert config.load(root).get("branches.protected") == ["three", "four"]


def test_an_empty_value_returns_the_key_to_its_default(root: Path) -> None:
    assert config.main(["set", "branches.change_prefix", ""]) == 0
    assert text(root) == TEMPLATE.replace("  change_prefix: loop/\n", "")
    assert config.load(root).get("branches.change_prefix") == "dev-loop/"


def test_a_refused_value_leaves_the_file_byte_for_byte(root: Path,
                                                        capsys: pytest.CaptureFixture[str]) -> None:
    assert config.main(["set", "size.advise", "5000"]) == 1
    assert "size.advise" in capsys.readouterr().err
    assert text(root) == TEMPLATE
    only_the_file(root)


def test_a_refused_write_leaves_the_agent_files_untouched(root: Path,
                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """Part E (m2): the config is written first; a refused write never retargets an agent."""
    roles = "roles:\n  planner:\n    agent_types: [planner]\n"
    (root / "dev-loop.yaml").write_text(TEMPLATE + roles, "utf-8")
    agent = root / ".claude" / "agents" / "planner.md"
    agent.parent.mkdir(parents=True)
    agent.write_text("---\nname: planner\nmodel: claude-opus-5-5\n---\nbody\n", "utf-8")
    before = (root / "dev-loop.yaml").read_text("utf-8")
    real = config_set.validate

    def edited_meanwhile(values: object) -> None:  # another writer, after the file was read
        real(values)
        (root / "dev-loop.yaml").write_text(before + "# edited meanwhile\n", "utf-8")

    monkeypatch.setattr(config_set, "validate", edited_meanwhile)
    with pytest.raises(ValueError, match="changed since it was read"):
        config_set.set_key(root, "roles.planner.model", "claude-sonnet-5-5")
    assert "model: claude-opus-5-5\n" in agent.read_text("utf-8")


def agents(root: Path, texts: dict[str, str]) -> dict[Path, str]:
    """Write a planner role over the named agent files; return each file and its text."""
    kinds = ", ".join(texts)
    roles = f"roles:\n  planner:\n    agent_types: [{kinds}]\n"
    (root / "dev-loop.yaml").write_text(TEMPLATE + roles, "utf-8")
    folder = root / ".claude" / "agents"
    folder.mkdir(parents=True)
    for kind, body in texts.items():
        (folder / f"{kind}.md").write_text(body, "utf-8")
    return {folder / f"{kind}.md": body for kind, body in texts.items()}


GOOD = "---\nname: planner\nmodel: claude-opus-5-5\n---\nbody\n"
BARE = "---\nname: planner\n---\nmodel: claude-opus-5-5 (the body, not the frontmatter)\n"


@pytest.mark.parametrize("texts", [{"planner": BARE}, {"planner": GOOD, "helper": BARE}])
def test_an_agent_file_with_no_model_line_is_refused_with_nothing_written(
        root: Path, texts: dict[str, str]) -> None:
    """Part F (M1): every agent file is checked before dev-loop.yaml or any agent is written."""
    files = agents(root, texts)
    before = (root / "dev-loop.yaml").read_bytes()
    with pytest.raises(ValueError, match="no model: line"):
        config_set.set_key(root, "roles.planner.model", "claude-sonnet-5-5")
    assert (root / "dev-loop.yaml").read_bytes() == before
    assert {path: path.read_text("utf-8") for path in files} == files


def test_new_files_are_neutral() -> None:
    files = ["tests/test_config_set_in_place.py", "src/dev_loop/config_set.py"]
    assert check([PLUGIN / name for name in files]) == []
