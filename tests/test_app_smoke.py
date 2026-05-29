from __future__ import annotations

from pathlib import Path

import pytest

from command_centre.app import DashboardApp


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
