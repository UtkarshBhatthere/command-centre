from __future__ import annotations

from typing import Any

from textual.containers import Vertical
from textual.widgets import DataTable, Label


_STATUS_ORDER = {"In Progress": 0, "In Review": 1, "To Do": 2}


class SprintTab(Vertical):
    DEFAULT_CSS = """
    SprintTab { padding: 0 1; }
    SprintTab > Label { padding: 0 1; }
    """

    def __init__(self, payload: dict[str, Any] | None) -> None:
        super().__init__()
        self.payload = payload or {"sprint_name": None, "tickets": []}

    def compose(self):
        yield Label(self.header_text(), id="sprint-header")
        table = DataTable(id="sprint-table", zebra_stripes=True)
        table.add_columns("Key", "Status", "Pri", "SP", "Summary")
        for t in self._sorted_tickets():
            table.add_row(
                t["key"],
                t["status"],
                t["priority"],
                "—" if t["story_points"] is None else f"{t['story_points']:g}",
                t["summary"],
                key=t["key"],
            )
        yield table
        if not self.payload.get("tickets"):
            yield Label(
                "No sprint tickets — press r to refresh.",
                id="sprint-empty",
            )

    def header_text(self) -> str:
        name = self.payload.get("sprint_name")
        if not name:
            return "No active sprint."
        return f"Active Sprint: {name}"

    def _sorted_tickets(self) -> list[dict]:
        return sorted(
            self.payload.get("tickets", []),
            key=lambda t: (_STATUS_ORDER.get(t["status"], 99), t.get("priority", "")),
        )

    def empty_message(self) -> str | None:
        """Return the empty-state message when there are no tickets, else None."""
        if not self.payload.get("tickets"):
            return "No sprint tickets — press r to refresh."
        return None

    def rows(self) -> list[tuple]:
        table = self.query_one(DataTable)
        return [
            tuple(table.get_row_at(i)) for i in range(table.row_count)
        ]

    def selected_key(self) -> str | None:
        table = self.query_one(DataTable)
        if table.row_count == 0:
            return None
        coord = table.cursor_coordinate
        try:
            return table.get_row_at(coord.row)[0]
        except Exception:
            return None

    def selected_url(self) -> str | None:
        key = self.selected_key()
        if not key:
            return None
        for t in self.payload.get("tickets", []):
            if t["key"] == key:
                return t["url"]
        return None
