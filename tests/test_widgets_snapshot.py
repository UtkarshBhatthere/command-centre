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


from textual.widgets import Tree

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
                    "primary_state": "open",
                    "checks_state": "none",
                    "new_activity": False,
                    "comment_count": 0,
                    "review_requested_of_me": False,
                    "mergeable": "MERGEABLE",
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
        # New rollup format: "·N PR ·N iss" totals replace the old
        # "(N PRs, N issues)" string. This repo's single PR is "open"
        # (no badge), so only the totals show.
        assert any(
            "canonical/microceph" in l and "·1 PR ·1 iss" in l for l in labels
        )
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


# ---------------------------------------------------------------------------
# Summary truncation tests
# ---------------------------------------------------------------------------

LONG_SUMMARY = "rbd: fix mirroring state machine under network partition and leader election"  # 74 chars


class _SprintLongSummaryApp(App):
    def compose(self) -> ComposeResult:
        yield SprintTab(
            {
                "sprint_name": "CEPH Sprint 99",
                "tickets": [
                    {
                        "key": "CEPH-9999",
                        "summary": LONG_SUMMARY,
                        "status": "To Do",
                        "status_category": "new",
                        "priority": "Medium",
                        "story_points": None,
                        "epic_key": None,
                        "url": "https://example/CEPH-9999",
                    }
                ],
            }
        )


@pytest.mark.asyncio
async def test_summary_truncated_with_ellipsis():
    """A summary longer than 60 chars must be truncated with '…' and fit within 60 chars."""
    app = _SprintLongSummaryApp()
    async with app.run_test() as pilot:
        tab = app.query_one(SprintTab)
        rows = tab.rows()
        assert rows, "Expected at least one row"
        summary_cell = str(rows[0][4])  # Summary is column index 4
        assert len(summary_cell) <= 60, f"Cell too long ({len(summary_cell)}): {summary_cell!r}"
        assert summary_cell.endswith("…"), f"No ellipsis: {summary_cell!r}"


@pytest.mark.asyncio
async def test_short_summary_not_truncated():
    """A summary of 60 chars or fewer must pass through unchanged (no trailing '…')."""
    app = _SprintApp()
    async with app.run_test() as pilot:
        tab = app.query_one(SprintTab)
        rows = tab.rows()
        # SAMPLE has "microceph crashloop" (19 chars) and "csi snapshot" (12 chars)
        summaries = [str(r[4]) for r in rows]
        assert "microceph crashloop" in summaries, f"Short summary altered: {summaries}"
        assert "csi snapshot" in summaries, f"Short summary altered: {summaries}"
        for s in summaries:
            assert not s.endswith("…"), f"Short summary got truncated: {s!r}"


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


# ---------------------------------------------------------------------------
# progress_label unit tests
# ---------------------------------------------------------------------------

from command_centre.widgets.epics_tab import progress_label


def test_progress_label_partial():
    result = progress_label(3, 9)
    assert "33%" in result
    assert "(3/9)" in result


def test_progress_label_zero_total():
    assert progress_label(0, 0) == "—"


def test_progress_label_full():
    result = progress_label(5, 5)
    assert "100%" in result
    assert "░" not in result


def test_progress_label_width_stable():
    bar_width = 10  # default width
    r1 = progress_label(3, 9)
    r2 = progress_label(1, 9)
    # Extract the bar portion (first `bar_width` chars of the result)
    assert r1[:bar_width].count("█") + r1[:bar_width].count("░") == bar_width
    assert r2[:bar_width].count("█") + r2[:bar_width].count("░") == bar_width


@pytest.mark.asyncio
async def test_epics_tab_label_shows_percent():
    class _Epics39App(App):
        def compose(self) -> ComposeResult:
            yield EpicsTab(
                {
                    "epics": [
                        {
                            "key": "CEPH-9000",
                            "summary": "Test epic",
                            "status": "In Progress",
                            "children_total": 9,
                            "children_done": 3,
                            "url": "https://example/CEPH-9000",
                        }
                    ]
                }
            )

    app = _Epics39App()
    async with app.run_test():
        tab = app.query_one(EpicsTab)
        labels = tab.epic_labels()
        assert any("33%" in l for l in labels)


# ---------------------------------------------------------------------------
# pr_label unit tests
# ---------------------------------------------------------------------------

from command_centre.widgets.repo_tab import pr_label


def test_pr_label_approved():
    result = pr_label({"number": 1, "title": "t", "role": "author", "review_decision": "APPROVED", "is_draft": False})
    assert "✓" in result


def test_pr_label_changes():
    result = pr_label({"number": 2, "title": "t", "role": "author", "review_decision": "CHANGES_REQUESTED", "is_draft": False})
    assert "✗" in result


def test_pr_label_pending_when_none():
    result = pr_label({"number": 3, "title": "t", "role": "author", "review_decision": None, "is_draft": False})
    assert "·" in result
    assert "✓" not in result
    assert "✗" not in result


def test_pr_label_draft():
    result = pr_label({"number": 4, "title": "t", "role": "author", "review_decision": None, "is_draft": True})
    assert "(draft)" in result


@pytest.mark.asyncio
async def test_repo_tab_pr_leaf_shows_glyph():
    # REPOS fixture PR has primary_state="open" → leading glyph "○".
    # (Old format used a "·" review-decision marker; replaced by the
    #  signal glyph per the repo-signals design.)
    app = _RepoApp()
    async with app.run_test():
        tab = app.query_one(RepoTab)
        labels = tab.pr_leaf_labels()
        assert labels, "Expected at least one PR leaf label"
        assert any(l.startswith("○") and "#421" in l for l in labels), (
            f"Expected '○' glyph leading PR label: {labels}"
        )


# ---------------------------------------------------------------------------
# Review-signal rollup + per-PR glyph/tag rendering
# ---------------------------------------------------------------------------

SIGNAL_REPOS = {
    "repos": [
        {
            "name": "canonical/microceph",
            "error": None,
            "prs": [
                {
                    "number": 421,
                    "title": "fix mirroring",
                    "role": "author",
                    "primary_state": "ready",
                    "checks_state": "passing",
                    "new_activity": True,
                    "comment_count": 2,
                    "review_decision": "APPROVED",
                    "review_requested_of_me": False,
                    "is_draft": False,
                    "mergeable": "MERGEABLE",
                    "url": "https://github.com/canonical/microceph/pull/421",
                },
                {
                    "number": 438,
                    "title": "csi snapshot edge case",
                    "role": "reviewer",
                    "primary_state": "action",
                    "checks_state": "passing",
                    "new_activity": False,
                    "comment_count": 0,
                    "review_decision": "CHANGES_REQUESTED",
                    "review_requested_of_me": False,
                    "is_draft": False,
                    "mergeable": "MERGEABLE",
                    "url": "https://github.com/canonical/microceph/pull/438",
                },
                {
                    "number": 455,
                    "title": "wip refactor",
                    "role": "author",
                    "primary_state": "draft",
                    "checks_state": "none",
                    "new_activity": False,
                    "comment_count": 0,
                    "review_decision": None,
                    "review_requested_of_me": False,
                    "is_draft": True,
                    "mergeable": "MERGEABLE",
                    "url": "https://github.com/canonical/microceph/pull/455",
                },
            ],
            "issues": [
                {
                    "number": 88,
                    "title": "osd flap",
                    "role": "assignee",
                    "url": "https://github.com/canonical/microceph/issues/88",
                },
            ],
        },
    ]
}


class _SignalRepoApp(App):
    def compose(self) -> ComposeResult:
        yield RepoTab(SIGNAL_REPOS)


@pytest.mark.asyncio
async def test_repo_rollup_badges_in_collapsed_label():
    app = _SignalRepoApp()
    async with app.run_test():
        tab = app.query_one(RepoTab)
        labels = tab.repo_labels()
        repo_line = next(l for l in labels if "canonical/microceph" in l)
        # ready=1, new=1, action=1 → all three badges; draft contributes none.
        assert "●1 ready" in repo_line
        assert "⬆1 new" in repo_line
        assert "⚠1 action" in repo_line
        assert "·3 PR ·1 iss" in repo_line


@pytest.mark.asyncio
async def test_repo_expanded_pr_rows_show_glyph_and_tags():
    app = _SignalRepoApp()
    async with app.run_test():
        tab = app.query_one(RepoTab)
        tree = tab.query_one(Tree)
        tree.root.children[0].expand()
        labels = tab.pr_leaf_labels()
        ready = next(l for l in labels if "#421" in l)
        assert ready.startswith("●")
        assert "[ci✓]" in ready
        assert "[⬆2]" in ready
        action = next(l for l in labels if "#438" in l)
        assert action.startswith("⚠")
        assert "[changes]" in action
        draft = next(l for l in labels if "#455" in l)
        assert draft.startswith("○")
        assert "[draft]" in draft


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


# ---------------------------------------------------------------------------
# Priority sub-sort within a status group
# ---------------------------------------------------------------------------

_PRIORITY_SUBSORT_PAYLOAD = {
    "active_sprint_id": 1,
    "sprint_name": "CEPH Sprint 50",
    "tickets": [
        {
            "key": "CEPH-LOW",
            "summary": "low priority ticket",
            "status": "To Do",
            "status_category": "new",
            "priority": "Low",
            "story_points": None,
            "epic_key": None,
            "url": "https://example/CEPH-LOW",
        },
        {
            "key": "CEPH-MED",
            "summary": "medium priority ticket",
            "status": "To Do",
            "status_category": "new",
            "priority": "Medium",
            "story_points": None,
            "epic_key": None,
            "url": "https://example/CEPH-MED",
        },
    ],
}


class _PrioritySubsortApp(App):
    def compose(self) -> ComposeResult:
        yield SprintTab(_PRIORITY_SUBSORT_PAYLOAD)


@pytest.mark.asyncio
async def test_priority_subsort_within_status():
    """Within the same status group, Medium must sort before Low (severity order, not alpha)."""
    app = _PrioritySubsortApp()
    async with app.run_test():
        tab = app.query_one(SprintTab)
        keys = [row[0] for row in tab.rows()]
        assert keys == ["CEPH-MED", "CEPH-LOW"], (
            f"Expected Medium before Low, got: {keys}"
        )
