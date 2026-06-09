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
    #
    # Option B: PR cards only exist when the repo is expanded, and
    # pr_leaf_labels() now returns the FULL multi-line card text (title +
    # 4 body lines). The card title line still leads with the signal glyph.
    app = _RepoApp()
    async with app.run_test() as pilot:
        tab = app.query_one(RepoTab)
        tab.toggle_repo(0)  # expand the microceph repo to mount its cards
        await pilot.pause()
        labels = tab.pr_leaf_labels()
        assert labels, "Expected at least one PR card"
        # Title line is the first line of the multi-line card text.
        assert any(
            l.split("\n")[0].startswith("○") and "#421" in l for l in labels
        ), f"Expected '○' glyph leading PR card title: {labels}"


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
                    # A rich, fully-populated ready PR so the card body lines
                    # all render (author, size, CI, reviews, activity, footer).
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
                    "author": "jamesbeedy",
                    "additions": 46,
                    "deletions": 11,
                    "changed_files": 2,
                    "created_at": "2026-05-29T12:00:00Z",
                    "updated_at": "2026-05-31T07:00:00Z",
                    "labels": ["area/rbd"],
                    "head_ref": "bdx/mirror-fix",
                    "last_comment": {
                        "login": "alice",
                        "created_at": "2026-05-31T07:00:00Z",
                    },
                    "reviewers": [{"login": "alice", "state": "APPROVED"}],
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
async def test_repo_expanded_pr_cards_show_glyph_and_body():
    """Option B: expanded repo renders multi-line PR cards (was one-line leaves).

    pr_leaf_labels() now returns the FULL card text (title + 4 body lines).
    We assert the title glyph plus the body content the card pulls from the
    cards.py helpers: author, "CI ✓ passing", "reviews:", new-activity "⬆",
    diff size ("+"/"files"), and the branch footer.
    """
    app = _SignalRepoApp()
    async with app.run_test() as pilot:
        tab = app.query_one(RepoTab)
        tab.toggle_repo(0)  # expand microceph → mount its PR cards
        await pilot.pause()
        cards = tab.pr_leaf_labels()

        ready = next(c for c in cards if "#421" in c)
        title = ready.split("\n")[0]
        assert title.startswith("●")
        # Body content sourced from cards.pr_card_lines / card helpers.
        assert "jamesbeedy" in ready
        assert "CI ✓ passing" in ready
        assert "reviews:" in ready
        assert "⬆" in ready  # new_activity → activity line leads with ⬆
        assert "+46/−11" in ready and "2 files" in ready  # card_size
        assert "branch: bdx/mirror-fix" in ready

        action = next(c for c in cards if "#438" in c)
        assert action.split("\n")[0].startswith("⚠")

        draft = next(c for c in cards if "#455" in c)
        assert draft.split("\n")[0].startswith("○")


@pytest.mark.asyncio
async def test_selected_item_returns_pr_data_dict():
    """selected_item() on a PR card returns that PR's data dict (app.py contract).

    The dict must carry kind/repo/number/url plus the PR fields, exactly what
    app.py._open_detail_for_current and _selected_identity depend on.
    """
    app = _SignalRepoApp()
    async with app.run_test() as pilot:
        tab = app.query_one(RepoTab)
        tab.toggle_repo(0)  # expand → cards mount; cursor restored to header
        await pilot.pause()
        # Move the cursor down onto the first PR card (#421).
        tab.action_cursor_down()
        await pilot.pause()
        item = tab.selected_item()
        assert item is not None
        assert item["kind"] == "pr"
        assert item["repo"] == "canonical/microceph"
        assert item["number"] == 421
        assert item["url"].endswith("/pull/421")
        assert tab.selected_url() == item["url"]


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
# Card lines TRUNCATE (with …), never wrap, when the card is narrow.
# Regression: when the detail pane opens it narrows the cards; the body lines
# used to soft-wrap into ragged 6-8 line cards. Design intent is truncation.
# ---------------------------------------------------------------------------

_LONG_REPO = {
    "repos": [
        {
            "name": "canonical/microceph",
            "error": None,
            "prs": [
                {
                    "number": 748,
                    "title": (
                        "fix: purgeOSD retries on any transient failure, "
                        "not just EBUSY exit code"
                    ),
                    "role": "author",
                    "primary_state": "ready",
                    "checks_state": "passing",
                    "new_activity": False,
                    "comment_count": 0,
                    "review_decision": "",
                    "review_requested_of_me": False,
                    "is_draft": False,
                    "mergeable": "MERGEABLE",
                    "author": "UtkarshBhatthere",
                    "additions": 37,
                    "deletions": 17,
                    "changed_files": 2,
                    "created_at": "2026-05-30T12:00:00Z",
                    "updated_at": "2026-05-31T12:00:00Z",
                    "labels": [],
                    "head_ref": "worktree-cephfs-replication-disable-flake",
                    "last_comment": None,
                    "reviewers": [],
                    "url": "https://github.com/canonical/microceph/pull/748",
                },
            ],
            "issues": [],
        }
    ]
}


class _NarrowRepoApp(App):
    def compose(self) -> ComposeResult:
        yield RepoTab(_LONG_REPO)


@pytest.mark.asyncio
async def test_card_lines_truncate_not_wrap_when_narrow():
    """A long title/branch in a narrow terminal truncates with … on ONE line.

    Renders the whole app at a deliberately small width so the card is narrow,
    reads the true painted text, and asserts: (a) an ellipsis appears, (b) the
    long title and branch tail do NOT appear in full (they were cut), and
    (c) no rendered line exceeds the terminal width (i.e. it didn't wrap to a
    new physical row by overflowing).
    """
    import io

    from rich.console import Console

    app = _NarrowRepoApp()
    async with app.run_test(size=(60, 30)) as pilot:
        tab = app.query_one(RepoTab)
        tab.toggle_repo(0)
        await pilot.pause()

        w, h = app.size
        console = Console(
            width=w,
            height=h,
            file=io.StringIO(),
            force_terminal=True,
            color_system="truecolor",
            record=True,
            legacy_windows=False,
            safe_box=False,
        )
        console.print(
            app.screen._compositor.render_update(
                full=True, screen_stack=app.app._background_screens, simplify=False
            )
        )
        text = console.export_text()
        lines = text.splitlines()

        # An ellipsis must appear (something was truncated at 60 cols).
        assert "…" in text, f"expected an ellipsis in narrow render:\n{text}"

        # The FULL long title must NOT survive intact (it was truncated).
        assert "not just EBUSY exit code" not in text, (
            "long title rendered in full — it wrapped instead of truncating"
        )
        # The branch tail must NOT appear on its own wrapped line.
        assert "replication-disable-flake" not in text, (
            "branch tail rendered — it wrapped instead of truncating"
        )

        # No painted line exceeds the terminal width (no overflow wrap).
        for ln in lines:
            assert len(ln) <= w, f"line exceeds width {w}: {ln!r}"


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


# ---------------------------------------------------------------------------
# IssueCard
# ---------------------------------------------------------------------------

from command_centre.widgets.repo_tab import IssueCard


_ISSUE_REPO = {
    "repos": [
        {
            "name": "canonical/microceph",
            "error": None,
            "prs": [],
            "issues": [
                {
                    "number": 88,
                    "title": "osd flap",
                    "state": "open",
                    "role": "assignee",
                    "url": "https://github.com/canonical/microceph/issues/88",
                    "author": "bob",
                    "created_at": "2026-05-24T10:00:00Z",
                    "updated_at": "2026-05-29T10:00:00Z",
                    "comment_count": 3,
                    "new_activity": True,
                    "last_comment": {"login": "you", "created_at": "2026-05-31T07:00:00Z"},
                },
            ],
        },
    ]
}


class _IssueApp(App):
    def compose(self) -> ComposeResult:
        yield RepoTab(_ISSUE_REPO)


@pytest.mark.asyncio
async def test_issue_card_renders_three_lines():
    app = _IssueApp()
    async with app.run_test() as pilot:
        tab = app.query_one(RepoTab)
        tab.toggle_repo(0)
        await pilot.pause()
        cards = list(tab.query(IssueCard).results(IssueCard))
        assert len(cards) == 1
        lines = cards[0].text.split("\n")
        assert len(lines) == 3
        assert lines[0] == "◉ #88  osd flap  [assignee]"
        assert lines[1].startswith("bob · opened")
        assert lines[2].startswith("⬆ 3 comments · last: you")


@pytest.mark.asyncio
async def test_issue_card_data_kind_is_issue():
    app = _IssueApp()
    async with app.run_test() as pilot:
        tab = app.query_one(RepoTab)
        tab.toggle_repo(0)
        await pilot.pause()
        card = list(tab.query(IssueCard).results(IssueCard))[0]
        assert card.data["kind"] == "issue"
        assert card.data["number"] == 88
        assert card.data["url"].endswith("/issues/88")


@pytest.mark.asyncio
async def test_issue_card_selectable_after_pr_cards():
    app = _IssueApp()
    async with app.run_test() as pilot:
        tab = app.query_one(RepoTab)
        tab.toggle_repo(0)
        await pilot.pause()
        # header (cursor restored) → down lands on the issue card
        await pilot.press("down")
        await pilot.pause()
        item = tab.selected_item()
        assert item is not None
        assert item["kind"] == "issue"
        assert tab.selected_url().endswith("/issues/88")


@pytest.mark.asyncio
async def test_issue_card_minimal_fields_does_not_crash():
    minimal = {
        "repos": [{
            "name": "r/r",
            "error": None,
            "prs": [],
            "issues": [{
                "number": 1, "title": "t", "state": "open",
                "role": "author", "url": "https://x/issues/1",
            }],
        }]
    }

    class _App(App):
        def compose(self) -> ComposeResult:
            yield RepoTab(minimal)

    app = _App()
    async with app.run_test() as pilot:
        tab = app.query_one(RepoTab)
        tab.toggle_repo(0)
        await pilot.pause()
        card = list(tab.query(IssueCard).results(IssueCard))[0]
        lines = card.text.split("\n")
        assert lines[0] == "◉ #1  t  [author]"
        assert lines[2] == "no comments"
