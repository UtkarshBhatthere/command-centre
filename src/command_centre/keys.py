from __future__ import annotations

from textual.binding import Binding


BINDINGS: list[Binding] = [
    Binding("1", "switch_tab('sprint')", "Sprint"),
    Binding("2", "switch_tab('epics')", "Epics"),
    Binding("3", "switch_tab('repository')", "Repos"),
    Binding("r", "refresh_all", "Refresh"),
    Binding("R", "refresh_current", "Refresh tab"),
    Binding("o", "open_url", "Open"),
    Binding("y", "yank", "Yank"),
    Binding("h", "hide_selected", "Hide"),
    Binding("colon", "open_cmdbar", "Cmd", show=False),
    Binding("escape", "close_detail", "Close detail", show=False),
    Binding("q", "quit", "Quit"),
    Binding("ctrl+c", "quit", "Quit", show=False),
]
