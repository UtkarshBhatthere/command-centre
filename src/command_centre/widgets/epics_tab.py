from __future__ import annotations

from typing import Any

from textual.containers import Vertical
from textual.widgets import Tree


class EpicsTab(Vertical):
    DEFAULT_CSS = "EpicsTab { padding: 0 1; }"

    def __init__(self, payload: dict[str, Any] | None) -> None:
        super().__init__()
        self.payload = payload or {"epics": []}

    def compose(self):
        tree: Tree = Tree(f"Epics ({len(self.payload.get('epics', []))})", id="epics-tree")
        tree.root.expand()
        for e in self.payload.get("epics", []):
            label = (
                f"{e['key']}  {e['summary']}  [{e['status']}]  "
                f"{e['children_done']}/{e['children_total']}"
            )
            tree.root.add(label, data=e, expand=False)
        yield tree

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
