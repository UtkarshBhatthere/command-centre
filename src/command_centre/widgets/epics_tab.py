from __future__ import annotations

from typing import Any

from textual.containers import Vertical
from textual.widgets import Label, Tree


def progress_label(done: int, total: int, width: int = 10) -> str:
    if total <= 0:
        return "—"
    pct = round(done / total * 100)
    filled = round(done / total * width)
    bar = "█" * filled + "░" * (width - filled)
    return f"{bar} {pct}% ({done}/{total})"


class EpicsTab(Vertical):
    DEFAULT_CSS = "EpicsTab { padding: 0 1; }"

    def __init__(self, payload: dict[str, Any] | None) -> None:
        super().__init__()
        self.payload = payload or {"epics": []}

    def compose(self):
        epics = self.payload.get("epics", [])
        tree: Tree = Tree(f"Epics ({len(epics)})", id="epics-tree")
        tree.root.expand()
        for e in epics:
            label = (
                f"{e['key']}  {e['summary']}  [{e['status']}]  "
                f"{progress_label(e['children_done'], e['children_total'])}"
            )
            tree.root.add(label, data=e, expand=False)
        yield tree
        if not epics:
            yield Label(
                "No epics assigned — press r to refresh.",
                id="epics-empty",
            )

    def empty_message(self) -> str | None:
        """Return the empty-state message when there are no epics, else None."""
        if not self.payload.get("epics"):
            return "No epics assigned — press r to refresh."
        return None

    def epic_labels(self) -> list[str]:
        tree = self.query_one(Tree)
        return [str(n.label) for n in tree.root.children]

    def selected_epic(self) -> dict | None:
        tree = self.query_one(Tree)
        node = tree.cursor_node
        if node is None or node.data is None:
            return None
        return node.data

    def selected_url(self) -> str | None:
        e = self.selected_epic()
        return e["url"] if e else None
