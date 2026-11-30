"""v0.4.25 part A3: `dl init` fills size.production, so the size cap is never silently off.

From the source folders it finds (src/, lib/, app/, packages/*/src, the package folder a
pyproject.toml or package.json names); with none, a placeholder that says the cap is off.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from dev_loop import config, init
from test_init import repo  # noqa: F401 - the fixture
from test_neutral import check

PLUGIN = Path(__file__).resolve().parents[1]


def production(root: Path) -> list[str]:
    init.init(root)
    assert config.load(root).error is None
    return yaml.safe_load((root / "dev-loop.yaml").read_text("utf-8"))["size"]["production"]


def folders(root: Path, *names: str) -> None:
    for name in names:
        (root / name).mkdir(parents=True)


def test_the_usual_source_folders_are_found(repo: Path) -> None:  # noqa: F811
    folders(repo, "src", "lib", "app", "tests", "docs")
    assert production(repo) == ["src/*", "lib/*", "app/*"]


def test_package_source_folders_are_found(repo: Path) -> None:  # noqa: F811
    folders(repo, "packages/one/src", "packages/two/docs")
    assert production(repo) == ["packages/*/src/*"]


def test_the_package_a_pyproject_names_is_found(repo: Path) -> None:  # noqa: F811
    folders(repo, "my_tool", "extra/part")
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "my-tool"\n[tool.setuptools]\npackages = ["extra.part", "gone"]\n',
        "utf-8")
    assert production(repo) == ["my_tool/*", "extra/part/*"]


def test_the_folder_a_package_json_names_is_found(repo: Path) -> None:  # noqa: F811
    folders(repo, "server")
    (repo / "package.json").write_text(json.dumps({"main": "server/index.js"}), "utf-8")
    assert production(repo) == ["server/*"]


def test_a_package_json_path_outside_the_project_is_ignored(repo: Path) -> None:  # noqa: F811
    (repo / "package.json").write_text(json.dumps({"main": "/abs/x.js", "module": "../up.js"}),
                                       "utf-8")
    assert production(repo) == []


@pytest.mark.parametrize("bad", ["{", "[project]\nname = 3\n"])
def test_a_broken_manifest_finds_nothing_from_it(repo: Path, bad: str) -> None:  # noqa: F811
    (repo / "pyproject.toml").write_text(bad, "utf-8")
    (repo / "package.json").write_text(bad, "utf-8")
    assert production(repo) == []


def test_with_no_source_folder_a_placeholder_says_the_cap_is_off(repo: Path) -> None:  # noqa: F811
    assert production(repo) == []
    text = (repo / "dev-loop.yaml").read_text("utf-8")
    assert "production: []  # size cap OFF until set: globs of the hand-written code" in text


@pytest.mark.parametrize("built", ["dist", "build", "out"])
def test_a_package_json_main_in_build_output_is_not_production(
        repo: Path, built: str) -> None:  # noqa: F811
    """0.4.25 F6: `"main": "dist/index.js"` names build output; source and src/ are the code."""
    folders(repo, built, "src", "web")
    (repo / "package.json").write_text(
        json.dumps({"main": f"{built}/index.js", "module": f"{built}/m.js"}), "utf-8")
    assert production(repo) == ["src/*"]
    (repo / "package.json").write_text(
        json.dumps({"main": f"{built}/index.js", "source": "web/index.ts"}), "utf-8")
    (repo / "dev-loop.yaml").unlink()
    assert production(repo) == ["src/*", "web/*"]


def test_new_files_are_neutral() -> None:
    names = ["tests/test_init_size.py", "src/dev_loop/init_size.py"]
    assert check([PLUGIN / name for name in names]) == []
