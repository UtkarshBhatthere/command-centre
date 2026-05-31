from __future__ import annotations

import types
from pathlib import Path

import pytest

from command_centre.app import DashboardApp
from command_centre.cache import Cache
from command_centre.sources.github import repo_cache_key


VALID_YAML = """\
jira:
  project_key: CEPH
  board_id: 1234
  epics_jql: 'project = CEPH AND issuetype = Epic'
github:
  repos:
    - canonical/microceph
ui:
  default_tab: sprint
  detail_pane: right
  refresh_key: r
  quit_key: q
"""


@pytest.fixture
def config_path(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("JIRA_BASE_URL", "https://example.atlassian.net")
    monkeypatch.setenv("JIRA_EMAIL", "u@example.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "tok")
    p = tmp_path / "config.yaml"
    p.write_text(VALID_YAML)
    return p


@pytest.mark.asyncio
async def test_app_boots_with_empty_cache(config_path: Path, tmp_path: Path):
    cache_root = tmp_path / "cache"
    app = DashboardApp(config_path=config_path, cache_root=cache_root)
    async with app.run_test() as pilot:
        # No crash. Default tab is sprint.
        from textual.widgets import TabbedContent
        assert app.query_one(TabbedContent).active == "sprint"
        await pilot.press("2")
        assert app.query_one(TabbedContent).active == "epics"
        await pilot.press("3")
        assert app.query_one(TabbedContent).active == "repository"


@pytest.mark.asyncio
async def test_refresh_reentrancy_guard(config_path: Path, tmp_path: Path):
    """Second refresh while first is in flight is rejected, not double-run."""
    cache_root = tmp_path / "cache"
    app = DashboardApp(config_path=config_path, cache_root=cache_root)
    async with app.run_test():
        app._refreshing = True
        called = {"jira": 0, "github": 0}

        async def fake_jira():
            called["jira"] += 1

        async def fake_github():
            called["github"] += 1

        app._refresh_jira = fake_jira  # type: ignore[method-assign]
        app._refresh_github = fake_github  # type: ignore[method-assign]
        await app.action_refresh_all()
        assert called == {"jira": 0, "github": 0}


@pytest.mark.asyncio
async def test_active_tab_widget_is_focused_on_mount(config_path: Path, tmp_path: Path):
    """Arrow keys work only if inner widget owns focus."""
    cache_root = tmp_path / "cache"
    app = DashboardApp(config_path=config_path, cache_root=cache_root)
    async with app.run_test():
        from textual.widgets import DataTable
        # Sprint tab is the default; its DataTable should hold focus.
        table = app.query_one(DataTable)
        assert app.focused is table


@pytest.mark.asyncio
async def test_sprint_table_uses_row_cursor(config_path: Path, tmp_path: Path):
    """Enter on a sprint row must emit RowSelected, which needs cursor_type='row'.

    With the default 'cell' cursor, Enter emits CellSelected and
    on_data_table_row_selected never fires, so detail never opens.
    """
    cache_root = tmp_path / "cache"
    app = DashboardApp(config_path=config_path, cache_root=cache_root)
    async with app.run_test():
        from textual.widgets import DataTable
        table = app.query_one(DataTable)
        assert table.cursor_type == "row"


@pytest.mark.asyncio
async def test_detail_hidden_by_default(config_path: Path, tmp_path: Path):
    cache_root = tmp_path / "cache"
    app = DashboardApp(config_path=config_path, cache_root=cache_root)
    async with app.run_test():
        assert app.detail.display is False


@pytest.mark.asyncio
async def test_esc_closes_detail(config_path: Path, tmp_path: Path):
    cache_root = tmp_path / "cache"
    app = DashboardApp(config_path=config_path, cache_root=cache_root)
    async with app.run_test():
        app.detail.display = True
        await app.action_close_detail()
        assert app.detail.display is False


@pytest.mark.asyncio
async def test_enter_opens_detail_panel(config_path: Path, tmp_path: Path, monkeypatch):
    """Enter on a seeded sprint row flips detail.display True before the fetch.

    We seed the sprint cache so a row exists and is selectable, stub the
    network fetch (offline-safe), and drive the handler the app uses for
    RowSelected. display must become True at the start of the open path.
    """
    cache_root = tmp_path / "cache"
    cache = Cache(cache_root)
    cache.save(
        "sprint",
        {
            "active_sprint_id": 1,
            "sprint_name": "CEPH Sprint 1",
            "tickets": [
                {
                    "key": "CEPH-1",
                    "summary": "seed ticket",
                    "status": "To Do",
                    "status_category": "new",
                    "priority": "Medium",
                    "story_points": None,
                    "epic_key": None,
                    "url": "https://example/CEPH-1",
                }
            ],
        },
    )

    async def fake_fetch(key):
        return {
            "key": key,
            "summary": "seed ticket",
            "status": "To Do",
            "description": "",
            "comments": [],
        }

    monkeypatch.setattr("command_centre.app.fetch_ticket_detail", fake_fetch)

    app = DashboardApp(config_path=config_path, cache_root=cache_root)
    async with app.run_test() as pilot:
        from textual.widgets import DataTable
        assert app.detail.display is False
        table = app.query_one(DataTable)
        assert table.row_count == 1
        table.focus()
        # selected_key() must still resolve under the row cursor.
        sprint = app._active_tab_widget()
        assert sprint.selected_key() == "CEPH-1"
        await pilot.press("enter")
        assert app.detail.display is True


@pytest.mark.asyncio
async def test_detail_focused_on_open(config_path: Path, tmp_path: Path, monkeypatch):
    """Opening detail moves keyboard focus to the DetailPane (a VerticalScroll).

    Focusing the pane is what lets native up/down/pageup/pagedown/home/end
    scroll the detail content. Mirrors test_enter_opens_detail_panel's setup.
    """
    cache_root = tmp_path / "cache"
    cache = Cache(cache_root)
    cache.save(
        "sprint",
        {
            "active_sprint_id": 1,
            "sprint_name": "CEPH Sprint 1",
            "tickets": [
                {
                    "key": "CEPH-1",
                    "summary": "seed ticket",
                    "status": "To Do",
                    "status_category": "new",
                    "priority": "Medium",
                    "story_points": None,
                    "epic_key": None,
                    "url": "https://example/CEPH-1",
                }
            ],
        },
    )

    async def fake_fetch(key):
        return {
            "key": key,
            "summary": "seed ticket",
            "status": "To Do",
            "description": "",
            "comments": [],
        }

    monkeypatch.setattr("command_centre.app.fetch_ticket_detail", fake_fetch)

    app = DashboardApp(config_path=config_path, cache_root=cache_root)
    async with app.run_test() as pilot:
        from textual.widgets import DataTable
        table = app.query_one(DataTable)
        table.focus()
        await pilot.press("enter")
        await pilot.pause()
        assert app.detail.display is True
        assert app.focused is app.detail
        # Sanity: focus left the DataTable so its arrow keys no longer win.
        assert app.focused is not table


@pytest.mark.asyncio
async def test_enter_on_repo_node_toggles_expand(config_path: Path, tmp_path: Path):
    """Enter on a repo group node (no 'kind') toggles expand/collapse."""
    cache_root = tmp_path / "cache"
    cache = Cache(cache_root)
    cache.save(
        repo_cache_key("canonical/microceph"),
        {
            "name": "canonical/microceph",
            "prs": [
                {
                    "number": 42,
                    "title": "fix: something",
                    "url": "https://github.com/canonical/microceph/pull/42",
                    "role": "author",
                    "primary_state": "ready",
                    "review_decision": "APPROVED",
                    "checks_state": "passing",
                    "new_activity": False,
                    "comment_count": 0,
                    "review_requested_of_me": False,
                    "is_draft": False,
                    "mergeable": "MERGEABLE",
                }
            ],
            "issues": [],
            "error": None,
        },
    )
    app = DashboardApp(config_path=config_path, cache_root=cache_root)
    async with app.run_test() as pilot:
        from textual.widgets import Tree, TabbedContent

        # Switch to the repository tab.
        await pilot.press("3")
        assert app.query_one(TabbedContent).active == "repository"

        repo_tab = app._active_tab_widget()
        tree = repo_tab.query_one(Tree)
        # The repo node is the first child of root; repos collapse-by-default.
        repo_node = tree.root.children[0]
        assert not repo_node.is_expanded, "repo node should start collapsed"

        # Fire on_tree_node_selected with a synthetic event carrying the repo node.
        await app.on_tree_node_selected(types.SimpleNamespace(node=repo_node))

        assert repo_node.is_expanded, "Enter on repo node should expand it"
        assert app.detail.display is False, "detail must NOT open for repo node"

        # A second Enter collapses it again.
        await app.on_tree_node_selected(types.SimpleNamespace(node=repo_node))
        assert not repo_node.is_expanded, "second Enter on repo node should collapse it"


@pytest.mark.asyncio
async def test_enter_on_repo_expands_via_keypress(config_path: Path, tmp_path: Path):
    """Real bug repro: a full Enter keypress on a collapsed repo node must expand it.

    Unlike test_enter_on_repo_node_toggles_expand (which calls the handler
    directly and so bypasses Textual's auto_expand-on-select), this drives the
    actual key path. With auto_expand=True the node auto-expands AND our handler
    toggles → double-toggle → stays collapsed. With auto_expand=False on the
    repo tree, our handler's toggle is the sole authority, so Enter expands a
    collapsed repo and collapses an expanded one.
    """
    cache_root = tmp_path / "cache"
    cache = Cache(cache_root)
    cache.save(
        repo_cache_key("canonical/microceph"),
        {
            "name": "canonical/microceph",
            "prs": [
                {
                    "number": 42,
                    "title": "fix: something",
                    "url": "https://github.com/canonical/microceph/pull/42",
                    "role": "author",
                    "primary_state": "ready",
                    "review_decision": "APPROVED",
                    "checks_state": "passing",
                    "new_activity": False,
                    "comment_count": 0,
                    "review_requested_of_me": False,
                    "is_draft": False,
                    "mergeable": "MERGEABLE",
                }
            ],
            "issues": [],
            "error": None,
        },
    )
    app = DashboardApp(config_path=config_path, cache_root=cache_root)
    async with app.run_test(size=(120, 35)) as pilot:
        from command_centre.widgets.repo_tab import RepoTab
        from textual.widgets import Tree, TabbedContent

        # Switch to the repository tab.
        await pilot.press("3")
        await pilot.pause()
        assert app.query_one(TabbedContent).active == "repository"

        tree = app.query_one(RepoTab).query_one(Tree)
        repo_node = tree.root.children[0]
        assert not repo_node.is_expanded, "repo node should start collapsed"
        assert app.detail.display is False

        # Target the repo node with the tree cursor. Root is line 0, the single
        # repo node is line 1. Set explicitly for headless determinism.
        tree.focus()
        tree.cursor_line = 1
        await pilot.pause()
        assert tree.cursor_node is repo_node, "cursor must be on the repo node"

        # Full Enter keypress: exercises Textual's select_cursor + auto_expand
        # plus our on_tree_node_selected handler — the real double-fire path.
        await pilot.press("enter")
        await pilot.pause()
        assert repo_node.is_expanded is True, (
            "Enter on a collapsed repo must expand it (double-toggle bug if False)"
        )
        assert app.detail.display is False, "detail must NOT open for repo node"

        # Enter again toggles back: expanded → collapsed (single-toggle both ways).
        await pilot.press("enter")
        await pilot.pause()
        assert repo_node.is_expanded is False, "second Enter must collapse the repo"
        assert app.detail.display is False


@pytest.mark.asyncio
async def test_enter_on_pr_leaf_opens_detail(config_path: Path, tmp_path: Path, monkeypatch):
    """Enter on a PR leaf (data has 'kind':'pr') opens the detail panel."""
    cache_root = tmp_path / "cache"
    cache = Cache(cache_root)
    cache.save(
        repo_cache_key("canonical/microceph"),
        {
            "name": "canonical/microceph",
            "prs": [
                {
                    "number": 42,
                    "title": "fix: something",
                    "url": "https://github.com/canonical/microceph/pull/42",
                    "role": "author",
                    "primary_state": "ready",
                    "review_decision": "APPROVED",
                    "checks_state": "passing",
                    "new_activity": False,
                    "comment_count": 0,
                    "review_requested_of_me": False,
                    "is_draft": False,
                    "mergeable": "MERGEABLE",
                }
            ],
            "issues": [],
            "error": None,
        },
    )

    async def fake_fetch_pr(repo, number):
        return {
            "number": number,
            "title": "fix: something",
            "state": "OPEN",
            "url": f"https://github.com/{repo}/pull/{number}",
            "body": "",
            "author": "bot",
            "created_at": "2024-01-01T00:00:00Z",
            "comments": [],
        }

    monkeypatch.setattr("command_centre.app.fetch_pr_detail", fake_fetch_pr)

    app = DashboardApp(config_path=config_path, cache_root=cache_root)
    async with app.run_test() as pilot:
        from textual.widgets import Tree, TabbedContent

        # Switch to the repository tab.
        await pilot.press("3")
        assert app.query_one(TabbedContent).active == "repository"

        repo_tab = app._active_tab_widget()
        tree = repo_tab.query_one(Tree)
        repo_node = tree.root.children[0]

        # Expand the repo node first so the PR leaf exists in the cursor path.
        await app.on_tree_node_selected(types.SimpleNamespace(node=repo_node))
        assert repo_node.is_expanded

        # Get the PR leaf (first child of the repo node).
        pr_leaf = repo_node.children[0]
        assert pr_leaf.data is not None and pr_leaf.data.get("kind") == "pr"

        assert app.detail.display is False
        await app.on_tree_node_selected(types.SimpleNamespace(node=pr_leaf))
        assert app.detail.display is True


def test_command_palette_disabled():
    """ENABLE_COMMAND_PALETTE=False prevents ctrl+p from crowding the footer.

    The Textual Footer widget appends the command-palette key at the right
    side of the footer *regardless* of the binding's show= flag, which was
    pushing the 'Yank' label off-screen.  Disabling the palette removes that
    injected key entirely.
    """
    assert DashboardApp.ENABLE_COMMAND_PALETTE is False


@pytest.mark.asyncio
async def test_ctrl_p_binding_absent(config_path: Path, tmp_path: Path):
    """ctrl+p must not appear in the app's active bindings when palette is off."""
    cache_root = tmp_path / "cache"
    app = DashboardApp(config_path=config_path, cache_root=cache_root)
    async with app.run_test():
        bound_keys = [key for key, _binding in app._bindings]
        assert "ctrl+p" not in bound_keys
