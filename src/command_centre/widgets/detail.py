from __future__ import annotations

from textual.containers import VerticalScroll
from textual.widgets import Static


_FAILURE_CONCLUSIONS = {
    "FAILURE",
    "CANCELLED",
    "TIMED_OUT",
    "STARTUP_FAILURE",
    "ERROR",
    "ACTION_REQUIRED",
}


def summarize_checks(checks: list[dict]) -> list[str]:
    """Render PR checks as display lines, hiding passing checks.

    - Any running (IN_PROGRESS/QUEUED) → "checks: N running…".
    - Concluded failures → "checks failed:" then "  ✗ <name>" per failure.
    - Running line and failures list both show when both are present.
    - No running and no failures → "checks: all passed ✓".
    """
    running = [c for c in checks if c.get("status") in {"IN_PROGRESS", "QUEUED"}]
    failures = [
        c
        for c in checks
        if c.get("status") == "COMPLETED" and c.get("conclusion") in _FAILURE_CONCLUSIONS
    ]
    lines: list[str] = []
    if running:
        lines.append(f"checks: {len(running)} running…")
    if failures:
        lines.append("checks failed:")
        lines.extend(f"  ✗ {c.get('name', '')}" for c in failures)
    if not running and not failures:
        lines.append("checks: all passed ✓")
    return lines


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
            extras.extend(summarize_checks(detail.get("checks", [])))
        text = "\n".join([header, "", body, ""] + extras)
        self._body.update(text)
