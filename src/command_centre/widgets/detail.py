from __future__ import annotations

from textual.containers import VerticalScroll
from textual.widgets import Static


class DetailPane(VerticalScroll):
    DEFAULT_CSS = """
    DetailPane { width: 60; height: 1fr; border-left: solid $accent; padding: 1; }
    DetailPane > Static { width: 1fr; }
    """

    def __init__(self) -> None:
        super().__init__()
        self.display = False
        self._body = Static("Select a row and press Enter for detail.", id="detail-body")

    def compose(self):
        yield self._body

    def show_loading(self, what: str) -> None:
        self._body.update(f"Loading {what}…")

    def show_error(self, msg: str) -> None:
        self._body.update(f"[red]Error:[/red] {msg}")

    def show_jira(self, detail: dict) -> None:
        lines = [
            f"[b]{detail['key']}[/b]  {detail['summary']}",
            f"Status: {detail['status']}",
            "",
            detail.get("description", "") or "(no description)",
            "",
            "[b]Comments:[/b]",
        ]
        for c in detail.get("comments", []):
            lines.append(f"— {c['author']} ({c['created'][:10]}): {c['body']}")
        self._body.update("\n".join(lines))

    def show_github(self, kind: str, repo: str, number: int, detail: dict) -> None:
        if "error" in detail:
            self.show_error(detail["error"])
            return
        header = f"[b]{kind.upper()} #{number}[/b]  {repo}  ({detail.get('state', '')})"
        body = detail.get("body", "") or "(empty)"
        extras: list[str] = []
        if kind == "pr":
            for r in detail.get("reviews", []):
                extras.append(f"review: {r['author']} → {r['state']}")
            for c in detail.get("checks", []):
                extras.append(f"check: {c['name']} → {c['conclusion']}")
        text = "\n".join([header, "", body, ""] + extras)
        self._body.update(text)
