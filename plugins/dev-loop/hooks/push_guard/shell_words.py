"""The push guard's reading of a command line: its simple commands, each as tokens.

Split on the shell operators outside quotes, with `sudo` / `env` / `export` wrappers dropped and
`bash -c '..'` opened, so a rule judges every command that would really run.
"""

from __future__ import annotations

import re
import shlex
import sys

ENV = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")  # a leading VAR=value prefix
SPLIT = re.compile(r"&&|\|\||[;|&`\n]")  # the shell operators that end one simple command
WRAP = {"sudo", "command", "builtin", "env", "export", "exec", "time", "nohup"}  # run what follows
SHELLS = {"bash", "sh", "zsh", "dash"}
LITERAL = re.compile(r"[^-+~$`*?\[{<>|&;()][^$`*?\[{<>|&;()]*")  # a folder word read as written
MOVER = re.compile(r"(?<![\w./\\-])(?:cd|pushd|popd)(?![\w./\\-])")  # the word, anywhere
REDIRECTS = re.compile(r"(?:\s+\d*(?:>>?|<|&>>?)\s*(?:&\d+|/dev/null))*\s*$")  # trailing (K2)
COMPOUND = "if|then|else|elif|fi|for|while|until|do|done|case|esac|function"
NOT_PLAIN = re.compile(rf"#|<<|[(){{}}`|]|\$'|(?<![\w./\\-])(?:{COMPOUND})(?![\w./\\-])")  # K2
LOGGED: list[str] = []  # the one stderr line for unparsable segments


def tool(token: str) -> str:
    """The program a token names: no directory, no .exe / .cmd, lower case."""
    return re.split(r"[\\/]", token)[-1].lower().removesuffix(".exe").removesuffix(".cmd")


def pieces(command: str) -> list[tuple[str, str]]:
    """The line split on `&&`, `||`, `;`, `|` and newline outside quotes (J3), each piece with the
    operator that follows it (K2: "" for the last)."""
    out, start, quote, at = [], 0, "", 0
    while at < len(command):
        char = command[at]
        if char == "\\" and quote != "'":
            at += 2
            continue
        if quote:
            quote = "" if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char in ";|\n" or command.startswith("&&", at):
            step = 2 if command.startswith(("&&", "||"), at) else 1
            out.append((command[start:at], command[at:at + step]))
            at += step
            start = at
            continue
        at += 1
    return [*out, (command[start:], "")]


def folder_move(piece: str, plain: bool = True) -> str | None:
    """Where a piece moves the folder: a literal path, a backtick when unknown, None for no move.

    A strict whitelist (J3): only exactly `cd <literal>` or `pushd <literal>` (optionally `--`
    first, `builtin` before, trailing redirections after) moves to a known folder; `pushd -n
    <literal>` is no move. Any other piece naming `cd`, `pushd` or `popd` anywhere (in `( )` or
    `{ }`, after an assignment or redirection, with extra words or options) is unknown. Not
    `plain` (K2: the line is not plain, or the move is not joined to what follows by `&&`), any
    piece naming them is unknown.
    """
    if not MOVER.search(piece):
        return None
    if not plain:
        return "`"
    try:
        words = shlex.split(piece[:REDIRECTS.search(piece).start()])  # type: ignore[union-attr]
    except ValueError:
        return "`"
    if words[:1] == ["builtin"]:
        words = words[1:]
    verb, rest = (words[0], words[1:]) if words else ("", [])
    if verb == "pushd" and rest[:1] == ["-n"] and len(rest) == 2 and LITERAL.fullmatch(rest[1]):
        return None
    if rest[:1] == ["--"]:
        rest = rest[1:]
    if verb in ("cd", "pushd") and len(rest) == 1 and LITERAL.fullmatch(rest[0]):
        return rest[0]
    return "`"


def lexed(command: str) -> list[list[str]]:
    """Each simple command's tokens, split on the shell operators outside quotes."""
    joined = command.replace("\\\n", " ")  # a backslash-newline continues the line
    lexer = shlex.shlex(joined, posix=True, punctuation_chars="();<>|&`\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    out: list[list[str]] = [[]]
    for token in lexer:  # ValueError on an unbalanced quote
        if token and set(token) <= set(lexer.punctuation_chars):
            out.append([])
        else:
            out[-1].append(token)
    return out


def loose(piece: str) -> list[str]:
    """One piece's tokens; an unparsable piece is allowed, and said once on stderr."""
    try:
        return shlex.split(piece)
    except ValueError:
        if not LOGGED:
            LOGGED.append(piece)
            print("push-guard: unparsable segment, allowed", file=sys.stderr)  # noqa: T201
        return []


def unwrap(tokens: list[str]) -> list[str]:
    """The tokens without a leading `sudo`, `command`, `env`, `export` (and flags)."""
    # ponytail: a wrapper flag's value (`sudo -u name git ..`) is not skipped; parse them if seen
    index = 0
    while index < len(tokens) and (tokens[index] in WRAP or (index and tokens[index][0] == "-")):
        index += 1
    return tokens[index:]


def script(tokens: list[str]) -> str | None:
    """The command line inside `bash -c '..'` (sh, zsh, `-lc`), else None."""
    if not tokens or tool(tokens[0]) not in SHELLS:
        return None
    flag = next((i for i, token in enumerate(tokens) if re.fullmatch(r"-[a-z]*c", token)), None)
    return tokens[flag + 1] if flag is not None and flag + 1 < len(tokens) else None


def segments(command: str, depth: int = 0) -> list[list[str]]:
    """Each simple command's tokens, wrappers dropped and `bash -c` opened.

    A heredoc or comment with a lone quote cannot be lexed whole and falls back to pieces.
    """
    try:
        raw = lexed(command)
    except ValueError:
        raw = [loose(piece) for piece in SPLIT.split(command)]
    out: list[list[str]] = []
    for tokens in map(unwrap, raw):
        inner = script(tokens) if depth < 3 else None  # noqa: PLR2004 - nesting, not a setting
        if inner is not None:
            out += segments(inner, depth + 1)
        elif tokens:
            out.append(tokens)
    return out
