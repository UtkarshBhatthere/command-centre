from __future__ import annotations

from pathlib import Path

import pytest
from textual.app import App, ComposeResult

from command_centre.cache import Cache
from command_centre.widgets.sprint_tab import SprintTab


SAMPLE = {
    "active_sprint_id": 99,
    "sprint_name": "CEPH Sprint 47",
    "tickets": [
        {
            "key": "CEPH-1234",
            "summary": "microceph crashloop",
            "status": "In Progress",
            "status_category": "indeterminate",
            "priority": "High",
            "story_points": 3.0,
            "epic_key": "CEPH-1100",
            "url": "https://example/CEPH-1234",
        },
        {
            "key": "CEPH-1240",
            "summary": "csi snapshot",
            "status": "In Review",
            "status_category": "indeterminate",
            "priority": "Medium",
            "story_points": 2.0,
            "epic_key": None,
            "url": "https://example/CEPH-1240",
        },
    ],
}


class _SprintApp(App):
    def compose(self) -> ComposeResult:
        yield SprintTab(SAMPLE)


@pytest.mark.asyncio
async def test_sprint_tab_renders_rows():
    app = _SprintApp()
    async with app.run_test() as pilot:
        tab = app.query_one(SprintTab)
        # DataTable widget should hold both keys.
        keys = [row[0] for row in tab.rows()]
        assert keys == ["CEPH-1234", "CEPH-1240"]
        # Sprint name visible in header label.
        assert "CEPH Sprint 47" in tab.header_text()
