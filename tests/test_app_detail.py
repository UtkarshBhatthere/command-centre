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
def app_paths(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("JIRA_BASE_URL", "https://example.atlassian.net")
    monkeypatch.setenv("JIRA_EMAIL", "u@example.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "tok")
    cfg = tmp_path / "config.yaml"
    cfg.write_text(VALID_YAML)
    return cfg, tmp_path / "cache"


@pytest.mark.asyncio
async def test_selected_url_empty_when_no_cache(app_paths):
    cfg, cache_root = app_paths
    app = DashboardApp(config_path=cfg, cache_root=cache_root)
    async with app.run_test():
        assert app._selected_url() is None


@pytest.mark.asyncio
async def test_active_tab_widget_after_switch(app_paths):
    """When user switches to the Repository tab, _active_tab_widget returns RepoTab."""
    cfg, cache_root = app_paths
    app = DashboardApp(config_path=cfg, cache_root=cache_root)
    async with app.run_test() as pilot:
        await pilot.press("3")
        from command_centre.widgets.repo_tab import RepoTab
        widget = app._active_tab_widget()
        assert isinstance(widget, RepoTab)
