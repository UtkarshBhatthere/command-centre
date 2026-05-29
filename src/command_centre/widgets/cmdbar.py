from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from textual.containers import Horizontal
from textual.widgets import Input, Label


_GH_URL_RE = re.compile(
    r"^https?://github\.com/([^/\s]+)/([^/\s]+?)(?:/|$)"
)
_REPO_RE = re.compile(r"^[^/\s]+/[^/\s]+$")


@dataclass(frozen=True)
class ParsedCommand:
    verb: str
    arg: str | None


def parse_command(line: str) -> ParsedCommand | None:
    if not line.startswith(":"):
        return None
    body = line[1:].strip()
    if not body:
        return None
    head, _, rest = body.partition(" ")
    rest = rest.strip()
    if head == "add":
        repo = _coerce_repo(rest)
        if repo is None:
            return None
        return ParsedCommand(verb="add", arg=repo)
    if head == "rm":
        if not _REPO_RE.match(rest):
            return None
        return ParsedCommand(verb="rm", arg=rest)
    if head == "refresh":
        return ParsedCommand(verb="refresh", arg=None)
    if head == "tab":
        if rest not in {"sprint", "epics", "repository"}:
            return None
        return ParsedCommand(verb="tab", arg=rest)
    if head == "hidden":
        return ParsedCommand(verb="hidden", arg=None)
    if head in {"q", "quit"}:
        return ParsedCommand(verb="quit", arg=None)
    return None


def _coerce_repo(arg: str) -> str | None:
    m = _GH_URL_RE.match(arg)
    if m:
        return f"{m.group(1)}/{m.group(2)}"
    if _REPO_RE.match(arg):
        return arg
    return None


class CommandBar(Horizontal):
    DEFAULT_CSS = """
    CommandBar { height: 1; }
    CommandBar > Label { width: 2; content-align: left middle; }
    CommandBar > Input { width: 1fr; }
    """

    def compose(self):
        yield Label(":")
        yield Input(
            id="cmd-input",
            placeholder="add owner/repo | rm owner/repo | refresh | tab sprint|epics|repository | hidden | q",
        )
