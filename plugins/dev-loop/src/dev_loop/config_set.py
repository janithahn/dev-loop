"""`dl config set <dotted> <value>`: the one key edited in place in dev-loop.yaml.

The Settings writer (config_write.write) rewrites the file from the values; here every other line
stays as it was: the header and inline comments, the order, every other key. The value is read as
YAML (empty: the key's lines go, so it reads as its default) and checked as the writer checks it
(an unknown key, the whole config validated; a model change rewrites the role's agent files,
each one's new text made before anything is written).
The edit is proven before it is written: the new file must load to exactly the checked values,
else nothing is written. The file is replaced through a temp file and an atomic rename
(store.write_durable); no .bak is left in the repository.

Interface:
    set_key(root: Path, dotted: str, text: str) -> None   # ValueError, OSError: nothing written
    edit(text: str, dotted: str, value: object, *, drop: bool = False) -> str   # the new text
"""

from __future__ import annotations

import copy
import re
from typing import TYPE_CHECKING, Any

import yaml

from .config import DEFAULTS, PROJECT, load, merge, upgraded
from .config_write import agent_texts, put, retargets, rewrite, text_of
from .dashboard import store
from .schema import validate

if TYPE_CHECKING:
    from pathlib import Path

CONTENT = re.compile(r"( *)(\S.*?)\r?$")  # a line's indent and text; blank and `#` lines skipped


def content(line: str) -> tuple[int, str] | None:
    found = CONTENT.match(line.rstrip("\n"))
    if not found or found.group(2).startswith("#"):
        return None
    return len(found.group(1)), found.group(2)


def block_end(lines: list[str], at: int) -> int:
    """Return the index after the last line of the value under the key at `at`."""
    indent, last = content(lines[at])[0], at  # type: ignore[index]
    for index in range(at + 1, len(lines)):
        found = content(lines[index])
        if found is None:
            continue
        if found[0] < indent or (found[0] == indent and not found[1].startswith("- ")):
            break
        last = index
    return last + 1


def find(lines: list[str], parts: list[str]) -> tuple[int, int]:
    """Return how many parts are keys in the file, block style, and the deepest one's line."""
    start, end, at = 0, len(lines), -1
    for depth, part in enumerate(parts):
        key = re.compile(rf"{re.escape(part)}:(\s|$)")
        indents = [found[0] for line in lines[start:end] if (found := content(line))]
        hit = [i for i in range(start, end) if (found := content(lines[i]))
               and found[0] == min(indents, default=-1) and key.match(found[1])]
        if not hit:
            return depth, at
        at = hit[0]
        start, end = at + 1, block_end(lines, at)
    return len(parts), at


def split(line: str) -> tuple[str, str, str]:
    """Return a key line's head (indent, key and colon), its value and its trailing comment."""
    head, rest = line[: line.index(":") + 1], line[line.index(":") + 1 :].rstrip("\r\n")
    quote = ""
    for index, char in enumerate(rest):
        if char in "'\"" and quote in ("", char):
            quote = "" if quote else char
        elif char == "#" and not quote and (index == 0 or rest[index - 1].isspace()):
            value = rest[:index].rstrip()
            return head, value.strip(), rest[len(value) :]
    return head, rest.strip(), ""


def flow(value: object) -> str:
    """Return the value as one line of YAML."""
    dumped = yaml.safe_dump([value], default_flow_style=True, width=1 << 30, sort_keys=False)
    return dumped.strip()[1:-1]


def edit(text: str, dotted: str, value: object, *, drop: bool = False) -> str:
    """Return text with the dotted key set to value (drop: removed), every other line kept."""
    lines, parts = text.splitlines(keepends=True), dotted.split(".")
    newline = "\r\n" if "\r\n" in text else "\n"
    depth, at = find(lines, parts)
    if depth == len(parts):
        head, _, comment = split(lines[at])
        kept = [] if drop else [f"{head} {flow(value)}{comment}{newline}"]
        return "".join(lines[:at] + kept + lines[block_end(lines, at) :])
    if drop:
        return text
    if depth and split(lines[at])[1]:  # a flow mapping above the key: that value replaced whole
        head, old, comment = split(lines[at])
        inner = yaml.safe_load(old) or {}
        if not isinstance(inner, dict):
            msg = f"{dotted}: {'.'.join(parts[:depth])} holds no mapping"
            raise ValueError(msg)
        node = inner
        for part in parts[depth:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value
        return "".join([*lines[:at], f"{head} {flow(inner)}{comment}{newline}",
                        *lines[at + 1 :]])
    end = block_end(lines, at) if depth else len(lines)
    under = [found[0] for line in lines[at + 1 : end] if (found := content(line))]
    parent = content(lines[at])[0] if depth else -2  # type: ignore[index]
    indent = min(under) if under else parent + 2
    added = [f"{' ' * (indent + 2 * n)}{part}:" for n, part in enumerate(parts[depth:])]
    added[-1] += f" {flow(value)}"
    before = lines[:end]
    if before and not before[-1].endswith("\n"):
        before[-1] += newline
    return "".join([*before, *(line + newline for line in added), *lines[end:]])


def set_key(root: Path, dotted: str, text: str) -> None:
    """Set one key in place; ValueError (a refused key or value) or OSError: nothing written."""
    path = root / PROJECT
    raw, loaded = text_of(path), load(root)
    if loaded.error:
        raise ValueError(loaded.error)
    defaults = yaml.safe_load(DEFAULTS.read_text(encoding="utf-8"))
    value = yaml.safe_load(text)
    values = copy.deepcopy(loaded.values)
    put(values, defaults, dotted, value)
    validate(values)
    targets = retargets(root, values, dotted)
    texts = agent_texts(targets)  # every refusal before anything is written
    new = edit(raw or "", dotted, value, drop=value is None)
    project = yaml.safe_load(new) or {}
    ours, names = merge(defaults, upgraded(project)[0]), list(values["managers"])
    if ours | {"managers": list(ours["managers"])} != values | {"managers": names}:  # as load()
        msg = f"{dotted}: cannot be edited in place; set it in {PROJECT} by hand"
        raise ValueError(msg)

    def unchanged() -> None:
        if text_of(path) != raw:
            msg = f"{PROJECT} changed since it was read; nothing written, try again"
            raise ValueError(msg)

    if new != (raw or ""):  # a default asked for and no file: none is made
        store.write_durable(path, new, unchanged)
    for agent, model, agent_text in texts:  # checked above; a refused config retargets no agent
        rewrite(agent, model, agent_text)
