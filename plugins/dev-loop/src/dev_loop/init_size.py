"""`dl init`'s size.production: the globs of the project's source folders, so the cap counts.

Found: src/, lib/, app/ and packages/*/src that exist, the package folder a pyproject.toml names
(`[project] name`, `[tool.setuptools] packages`) and the folder of a package.json's source,
main or module file (never dist/, build/ or out/: build output). With none, a placeholder
that says the cap is off until set (dl doctor is red).
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path, PurePosixPath

FOLDERS = ("src", "lib", "app")
BUILT = ("dist", "build", "out")  # a package.json main/module there is build output
PLACEHOLDER = (
    "  production: []  # size cap OFF until set: globs of the hand-written code, e.g. src/*")


def pyproject(root: Path) -> list[str]:
    """Return the package folders a pyproject.toml names; [] when it has none or is unreadable."""
    try:
        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        names = [str(data.get("project", {}).get("name", "")).lower().replace("-", "_")]
        names += [str(name).replace(".", "/") for name in
                  data.get("tool", {}).get("setuptools", {}).get("packages", [])]
    except (OSError, ValueError, AttributeError, TypeError):
        return []
    return [name for name in names if name]


def package_json(root: Path) -> list[str]:
    """Return the top folder of a package.json's source, main or module file.

    A main or module under dist/, build/ or out/ is build output, never production code.
    """
    try:
        data = json.loads((root / "package.json").read_text(encoding="utf-8"))
        files = [(key, data.get(key)) for key in ("source", "main", "module")]
    except (OSError, ValueError, AttributeError):
        return []
    parts = [(key, PurePosixPath(name).parts) for key, name in files if isinstance(name, str)]
    return [part[0] for key, part in parts if len(part) > 1 and part[0] not in (".", "..", "/")
            and (key == "source" or part[0] not in BUILT)]


def globs(root: Path) -> list[str]:
    """Return the size.production globs for the folders found under root, in a stable order."""
    found = [name for name in FOLDERS if (root / name).is_dir()]
    found += ["packages/*/src"] if any(root.glob("packages/*/src/")) else []
    found += [name for name in pyproject(root) + package_json(root) if (root / name).is_dir()]
    return [f"{name}/*" for name in dict.fromkeys(found)]


def section(root: Path) -> str:
    """Return the size section dev-loop.yaml is given: the globs found, or the placeholder."""
    found = globs(root)
    if not found:
        return f"size:\n{PLACEHOLDER}\n"
    note = "found by dl init: what the size cap counts"
    return f"size:\n  production: {json.dumps(found)}  # {note}\n"
