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


from command_centre.widgets.epics_tab import EpicsTab


EPICS = {
    "epics": [
        {
            "key": "CEPH-1100",
            "summary": "26.10 CSI scaling",
            "status": "In Progress",
            "children_total": 18,
            "children_done": 12,
            "url": "https://example/CEPH-1100",
        },
        {
            "key": "CEPH-1101",
            "summary": "Perf test harness",
            "status": "To Do",
            "children_total": 9,
            "children_done": 3,
            "url": "https://example/CEPH-1101",
        },
    ]
}


class _EpicsApp(App):
    def compose(self) -> ComposeResult:
        yield EpicsTab(EPICS)


@pytest.mark.asyncio
async def test_epics_tab_lists_epics():
    app = _EpicsApp()
    async with app.run_test():
        tab = app.query_one(EpicsTab)
        labels = tab.epic_labels()
        assert any("CEPH-1100" in l and "12/18" in l for l in labels)
        assert any("CEPH-1101" in l and "3/9" in l for l in labels)


from command_centre.widgets.repo_tab import RepoTab


REPOS = {
    "repos": [
        {
            "name": "canonical/microceph",
            "error": None,
            "prs": [
                {
                    "number": 421,
                    "title": "fix crashloop",
                    "state": "OPEN",
                    "is_draft": False,
                    "author": "utkarshbhatt",
                    "role": "author",
                    "review_decision": "REVIEW_REQUIRED",
                    "url": "https://github.com/canonical/microceph/pull/421",
                },
            ],
            "issues": [
                {
                    "number": 88,
                    "title": "osd flap",
                    "state": "open",
                    "role": "assignee",
                    "url": "https://github.com/canonical/microceph/issues/88",
                },
            ],
        },
        {
            "name": "canonical/charm-microceph",
            "error": "gh: not authenticated",
            "prs": [],
            "issues": [],
        },
    ]
}


class _RepoApp(App):
    def compose(self) -> ComposeResult:
        yield RepoTab(REPOS)


@pytest.mark.asyncio
async def test_repo_tab_groups_by_repo():
    app = _RepoApp()
    async with app.run_test():
        tab = app.query_one(RepoTab)
        labels = tab.repo_labels()
        assert any("canonical/microceph" in l and "(1 PRs, 1 issues)" in l for l in labels)
        # Repo with error shows error label.
        assert any("charm-microceph" in l and "ERROR" in l for l in labels)


# ---------------------------------------------------------------------------
# Empty-state tests
# ---------------------------------------------------------------------------


class _SprintEmptyApp(App):
    def compose(self) -> ComposeResult:
        yield SprintTab({"sprint_name": "Pulse X", "tickets": []})


class _SprintNoneApp(App):
    def compose(self) -> ComposeResult:
        yield SprintTab(None)


@pytest.mark.asyncio
async def test_sprint_tab_empty_message():
    app = _SprintEmptyApp()
    async with app.run_test():
        tab = app.query_one(SprintTab)
        msg = tab.empty_message()
        assert msg is not None
        assert "refresh" in msg.lower()


@pytest.mark.asyncio
async def test_sprint_tab_empty_message_none_payload():
    app = _SprintNoneApp()
    async with app.run_test():
        tab = app.query_one(SprintTab)
        msg = tab.empty_message()
        assert msg is not None
        assert "refresh" in msg.lower()


@pytest.mark.asyncio
async def test_sprint_tab_non_empty_has_no_empty_message():
    app = _SprintApp()
    async with app.run_test():
        tab = app.query_one(SprintTab)
        assert tab.empty_message() is None


class _EpicsEmptyApp(App):
    def compose(self) -> ComposeResult:
        yield EpicsTab({"epics": []})


@pytest.mark.asyncio
async def test_epics_tab_empty_message():
    app = _EpicsEmptyApp()
    async with app.run_test():
        tab = app.query_one(EpicsTab)
        msg = tab.empty_message()
        assert msg is not None
        assert "refresh" in msg.lower()


@pytest.mark.asyncio
async def test_epics_tab_non_empty_has_no_empty_message():
    app = _EpicsApp()
    async with app.run_test():
        tab = app.query_one(EpicsTab)
        assert tab.empty_message() is None


class _RepoEmptyApp(App):
    def compose(self) -> ComposeResult:
        yield RepoTab({"repos": []})


@pytest.mark.asyncio
async def test_repo_tab_empty_message():
    app = _RepoEmptyApp()
    async with app.run_test():
        tab = app.query_one(RepoTab)
        msg = tab.empty_message()
        assert msg is not None
        assert ":add" in msg


@pytest.mark.asyncio
async def test_repo_tab_non_empty_has_no_empty_message():
    app = _RepoApp()
    async with app.run_test():
        tab = app.query_one(RepoTab)
        assert tab.empty_message() is None
