"""The shell half of hooks/rules-guard.py: the files a Bash command writes, read from its words.

`written(command, cwd)` yields the path each simple command writes or removes: a redirect's
target (`>`, `>>`, `&>`; `2>&1` and `>/dev/null` name no file of ours), the files of tee, mv, rm
and truncate, the last argument of cp, dd's `of=`, the files of an in-place sed or perl, the
paths of git checkout, restore, rm and mv, and a literal path an interpreter's program opens for
writing, writes, renames or removes. A `cd` moves the folder the next relative path is read from, and the
text of `bash -c` is read as a command of its own.

ponytail: words only. A path built from a variable, a script file, `find -exec` or `xargs`
is not seen, and a quoted `>` reads as a redirect. A real shell parser if it matters.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Iterator

OPERATORS = ";|&()<>\n"
WRAPPERS = {"sudo", "env", "command", "time", "nohup", "exec"}
BACKGROUND = {"nohup", "setsid", "disown"}  # a command that outlives its call
ASSIGNMENT = re.compile(r"\w+=.*", re.DOTALL)
SHELLS = {"bash", "sh", "zsh", "dash"}
INTERPRETERS = re.compile(r"python[\d.]*|node|ruby|perl|deno|bun")
EVERY = {"tee", "truncate", "mv", "rm", "unlink", "shred"}  # each plain argument is written
LAST = {"cp", "install", "ln"}  # the last one is
IN_PLACE = re.compile(r"-[a-zE0]*i|--in-place")  # -i, -pi, -Ei.bak; never perl's -Mstrict
GIT = {"checkout", "restore", "rm", "mv"}
QUOTED = r"""\(\s*['"]([^'"]+)['"]"""  # a call's literal first argument
OPENED = re.compile(  # the literal paths a program writes: open(p, "a"), Path(p).open("a"), ...
    rf"""open{QUOTED}\s*,\s*['"][wax]"""
    rf"""|Path{QUOTED}\)\.(?:open\(\s*['"][wax]|write_|unlink|rename|replace|touch)"""
    rf"""|(?:appendFile|writeFile|unlink|rm|truncate|rename|remove)\w*{QUOTED}"""
)


class Simple(NamedTuple):
    """One simple command: its name, arguments, redirect targets and working folder."""

    name: str
    args: list[str]
    targets: list[str]
    cwd: Path


def lex(command: str) -> shlex.shlex:
    """Return the lexer that reads a command into words and operators."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=OPERATORS)
    lexer.whitespace, lexer.whitespace_split = " \t\r", True
    return lexer


AFTER_KEYWORD = re.compile(r"(?:^|[\s;|&(])(?:while|if|for|until)\Z")  # `while((`: arithmetic
HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*\\?(['\"]?)([\w.-]+)\2")  # <<EOF, <<-'EOF', <<\EOF


def quote_end(command: str, start: int, *, escapes: bool = False) -> int:
    """Return where the quote opened at `start` closes; ValueError when it never does.

    A backslash escapes inside "..." and, with `escapes`, inside an ANSI-C $'...'. Inside "..."
    a `$( )` is read whole, its own quotes included: "$(echo "it's")" is one string.
    """
    mark, at = command[start], start + 1
    while at < len(command) and command[at] != mark:
        if mark == '"' and command.startswith("$(", at):
            at = paren_end(command, at + 1) + 1
        else:
            at += 2 if (mark == '"' or escapes) and command[at] == "\\" else 1
    if at >= len(command):
        raise ValueError("no closing quotation")
    return at


def paren_end(command: str, start: int) -> int:
    """Return where the `(` at `start` closes, quotes skipped; ValueError when it never does."""
    depth, at = 0, start
    while at < len(command):
        char = command[at]
        if char in "'\"":
            at = quote_end(command, at)
        elif char == "\\":
            at += 1
        elif char in "()":
            depth += 1 if char == "(" else -1
            if not depth:
                return at
        at += 1
    raise ValueError("no closing parenthesis")


def past_bodies(command: str, at: int, opened: list[re.Match[str]]) -> int:
    """Return where the heredoc bodies starting at `at` end: after each one's delimiter line."""
    for heredoc in opened:
        while at < len(command):
            end = command.find("\n", at)
            end = len(command) if end < 0 else end
            line, at = command[at:end], end + 1
            if (line.lstrip("\t") if heredoc[1] else line) == heredoc[3]:
                break
    return at


def arithmetic_end(command: str, at: int) -> int | None:
    """Return where the arithmetic `$((` or command-start `((` at `at` closes, else None.

    It is arithmetic only when the inner `(` closes right before an outer `)`, as in bash:
    `$((nohup srv &) )` is a `$(` holding a `( )` subshell, never arithmetic. A `((` right after
    `while`, `if`, `for` or `until` is arithmetic too. One holding a `$(` or a backtick is None:
    bash runs that command, so its words are read.
    """
    start = at + 1 if command[at] == "$" else at
    if not command.startswith("((", start):
        return None
    if command[at] != "$" and at and command[at - 1] not in " \t\n;|&(" \
            and not AFTER_KEYWORD.search(command, 0, at):
        return None
    inner = paren_end(command, start + 1)
    if "$(" in command[start + 2:inner] or "`" in command[start + 2:inner]:
        return None  # bash runs a command substitution inside arithmetic: read it as commands
    return inner + 1 if command[inner + 1:inner + 2] == ")" else None


def comment_starts(command: str, at: int) -> bool:
    """True when the `#` at `at` starts a word, so a comment runs to the end of the line."""
    return command[at] == "#" and (not at or command[at - 1] in " \t\n;|&()<>")


def words_only(command: str, *, quotes: bool = False) -> str:
    """The command with each quoted string emptied and each heredoc body dropped: its words.
    With `quotes`, a quoted string is kept as written (a path in quotes stays a path).

    A comment is dropped to the end of its line, and `$(( ))` or `(( ))` arithmetic reads as one
    word (its `<<` and `>` are no heredoc or redirect).
    """
    out: list[str] = []
    opened: list[re.Match[str]] = []
    at = 0
    while at < len(command):
        char, heredoc = command[at], HEREDOC.match(command, at)
        if char == "\\":
            out.append(command[at:at + 2])
            at += 2
        elif comment_starts(command, at):
            end = command.find("\n", at)
            at = len(command) if end < 0 else end
        elif char in "$(" and (end := arithmetic_end(command, at)) is not None:
            out.append("0")
            at = end + 1
        elif char in "'\"" or command.startswith("$'", at):
            end = quote_end(command, at + (char == "$"), escapes=char == "$") + 1
            out.append(command[at:end] if quotes else "''")
            at = end
        elif heredoc:
            opened.append(heredoc)
            out.append("<<''")
            at = heredoc.end()
        elif char == "\n" and opened:
            out.append(char)
            at, opened = past_bodies(command, at + 1, opened), []
        else:
            out.append(char)
            at += 1
    return "".join(out)


def backgrounds(command: str) -> bool:
    """True if a command has a lone `&` or starts nohup, setsid or disown (`a && b` is not).

    Only the command's words are judged (words_only): a heredoc body or a quoted text is not.
    ponytail: a `bash -c` text is not read.
    """
    command = words_only(command)
    if "&" in list(lex(command)):
        return True
    skip = WRAPPERS - {"nohup"}
    for words, _ in split(command):
        while words and (words[0] in skip or ASSIGNMENT.fullmatch(words[0])):
            words = words[1:]
        if words and words[0] in BACKGROUND:
            return True
    return False


def lone_ampersand(command: str, spans: bool = True) -> int | None:
    """Return the offset of the first lone `&`, else None. Quote-blind but for one form (D18).

    A raw scan, independent of words_only. Its one quoting form is a single-quoted span that opens
    and closes on one line; an `&` inside one is ignored. A span counts only while no `"`, backtick
    or `$'` came before it and no earlier `'` was left open: past those, a `'` may be text bash does
    not read as a quote, so it hides nothing. An `&` after an odd number of backslashes is literal.
    `&&`, `>&`, `<&`, `&>`, `|&` and the case terminators `;&`, `;;&` are not lone when their other
    character is unescaped. Not `spans` (a text `eval` or `bash -c` reads again, K3): none counts.
    """
    at = 0
    while at < len(command):
        char = command[at]
        if char in '"`' or command.startswith("$'", at):
            spans = False
        elif char == "'" and spans and not escaped(command, at):
            close = command.find("'", at + 1)
            if close != -1 and "\n" not in command[at:close]:
                at = close
            else:
                spans = False  # a quote left open: a plain character, and no later span counts
        elif char == "&" and not escaped(command, at) and lone(command, at):
            return at
        at += 1
    return None


def escaped(command: str, at: int) -> bool:
    """True when an odd number of backslashes stand right before `at`."""
    return (at - len(command[:at].rstrip("\\"))) % 2 == 1


def lone(command: str, at: int) -> bool:
    """True when the `&` at `at` is not one half of `&&`, `>&`, `&>`, `<&`, `|&` or `;&` (K4)."""
    before = at > 0 and command[at - 1] in "&<>|;" and not escaped(command, at - 1)
    return not before and command[at + 1:at + 2] not in ("&", ">")


def split(command: str) -> Iterator[tuple[list[str], list[str]]]:
    """Yield each simple command's words and redirect targets.

    A command whose words cannot be read whole (an apostrophe in a heredoc body, a commit
    message) is read again with its heredoc bodies dropped, quoted text kept. A body a shell runs
    (`bash <<EOF`) is read as words whenever the whole command can be.
    """
    try:
        lexer: list[str] = list(lex(command))
    except ValueError:
        lexer = list(lex(words_only(command, quotes=True)))
    words: list[str] = []
    targets: list[str] = []
    redirect = False
    for token in lexer:
        if token and set(token) <= set(OPERATORS):
            redirect = ">" in token
            if set(token) & set(";|()\n") or token in {"&", "&&"}:
                yield words, targets
                words, targets = [], []
        elif redirect:
            targets.append(token)
            redirect = False
        else:
            words.append(token)
    yield words, targets


def commands(command: str, cwd: Path) -> Iterator[Simple]:
    """Yield each simple command, a `bash -c` text's own commands before the one that runs it."""
    for words, targets in split(command):
        while words and (words[0] in WRAPPERS or ASSIGNMENT.fullmatch(words[0])):
            words = words[1:]
        if not words:
            continue
        name, args = Path(words[0]).name, words[1:]
        if name == "cd" and args:
            cwd = cwd / Path(args[-1]).expanduser()
        for shell, flag, text in zip(words, words[1:], words[2:]):
            if Path(shell).name in SHELLS and re.fullmatch(r"-\w*c", flag):
                yield from commands(text, cwd)
        yield Simple(name, args, targets, cwd)


def changed(name: str, args: list[str]) -> list[str]:
    """Return the arguments the command writes, by its name."""
    plain = [arg for arg in args if not arg.startswith("-")]
    if name in EVERY:
        return plain
    if name in LAST:
        return plain[-1:]
    if name == "dd":
        return [arg[3:] for arg in args if arg.startswith("of=")]
    if name in {"sed", "perl", "ruby"} and any(IN_PLACE.match(arg) for arg in args):
        return plain
    if name == "git" and plain[:1] and plain[0] in GIT:
        return plain[1:]
    if INTERPRETERS.fullmatch(name):
        return [path for arg in args for found in OPENED.findall(arg) for path in found if path]
    return []


def written(command: str, cwd: Path) -> Iterator[Path]:
    """Yield each path the command writes, resolved from the folder its command runs in."""
    for simple in commands(command, cwd):
        for word in (*simple.targets, *changed(simple.name, simple.args)):
            yield simple.cwd / Path(word).expanduser()
