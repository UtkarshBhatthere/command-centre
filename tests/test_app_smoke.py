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
