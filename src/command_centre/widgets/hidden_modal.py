from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Label, ListItem, ListView

_ID_SAFE_RE = re.compile(r"[^A-Za-z0-9_-]")


def _safe_id(value: str) -> str:
    """Sanitize an identity string into a Textual-valid widget id.

    Identity strings contain `/` and `#` which are illegal in widget ids,
    so this is lossy and NOT used to recover the real id — selection maps
    back by list index instead. Prefixed to avoid leading-digit ids.
    """
    return "hi-" + _ID_SAFE_RE.sub("_", value)


class HiddenModal(ModalScreen):
    BINDINGS = [Binding("escape", "dismiss_modal", "Close")]

    DEFAULT_CSS = """
    HiddenModal {
        align: center middle;
    }
    HiddenModal > #hidden-modal {
        width: 70;
        max-width: 90%;
        height: auto;
        max-height: 80%;
        border: thick $accent;
        background: $surface;
        padding: 1 2;
    }
    HiddenModal > #hidden-modal > #hidden-list {
        height: auto;
        max-height: 20;
    }
    """

    def __init__(
        self, hidden_ids: Iterable[str], on_unhide: Callable[[str], None]
    ) -> None:
        super().__init__()
        self._ids: list[str] = sorted(hidden_ids)
        self._on_unhide = on_unhide

    def compose(self) -> ComposeResult:
        with Vertical(id="hidden-modal"):
            yield Label("Hidden items — Enter to unhide, Esc to close")
            if not self._ids:
                yield Label("(nothing hidden)", id="hidden-empty")
            yield ListView(
                *[ListItem(Label(i), id=_safe_id(i)) for i in self._ids],
                id="hidden-list",
            )

    def id_at(self, index: int | None) -> str | None:
        """Map a ListView selection index back to the real identity string."""
        if index is None:
            return None
        if 0 <= index < len(self._ids):
            return self._ids[index]
        return None

    async def on_list_view_selected(self, event: ListView.Selected) -> None:
        # ListView.Selected carries `.index`; fall back to the list_view's
        # current index if absent for any reason.
        index = getattr(event, "index", None)
        if index is None:
            index = event.list_view.index
        real_id = self.id_at(index)
        if real_id is not None:
            self._on_unhide(real_id)
        self.dismiss()

    def action_dismiss_modal(self) -> None:
        self.dismiss()
