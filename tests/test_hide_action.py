from __future__ import annotations

from pathlib import Path

import pytest

from command_centre.app import DashboardApp
from command_centre.cache import Cache
from command_centre.hidden_store import HiddenStore
from command_centre.widgets.hidden_modal import HiddenModal, _safe_id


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


def _seed_sprint(cache_root: Path) -> None:
    cache = Cache(cache_root)
    cache.save(
        "sprint",
        {
            "active_sprint_id": 1,
            "sprint_name": "CEPH Sprint 1",
            "tickets": [
                {
                    "key": "CEPH-1",
                    "summary": "first ticket",
                    "status": "To Do",
                    "status_category": "new",
                    "priority": "Medium",
                    "story_points": None,
                    "epic_key": None,
                    "url": "https://example/CEPH-1",
                },
                {
                    "key": "CEPH-2",
                    "summary": "second ticket",
                    "status": "To Do",
                    "status_category": "new",
                    "priority": "Low",
                    "story_points": None,
                    "epic_key": None,
                    "url": "https://example/CEPH-2",
                },
            ],
        },
    )


@pytest.mark.asyncio
async def test_hide_sprint_ticket_filters_it(config_path: Path, tmp_path: Path):
    cache_root = tmp_path / "cache"
    _seed_sprint(cache_root)
    store = HiddenStore(tmp_path / "hidden.yaml")
    app = DashboardApp(
        config_path=config_path, cache_root=cache_root, hidden_store=store
    )
    async with app.run_test() as pilot:
        from textual.widgets import DataTable

        table = app.query_one(DataTable)
        table.focus()
        # Cursor on row 0; sorted tickets put CEPH-1 first.
        sprint = app._active_tab_widget()
        hidden_key = sprint.selected_key()
        assert hidden_key == "CEPH-1"

        await app.action_hide_selected()
        await pilot.pause()  # let _reload_tabs remount + compose the new tab

        assert hidden_key in app.hidden_store.all()
        # After reload, the hidden key is gone from the rendered rows.
        sprint = app._active_tab_widget()
        keys = [row[0] for row in sprint.rows()]
        assert hidden_key not in keys
        assert "CEPH-2" in keys


@pytest.mark.asyncio
async def test_hide_nothing_selected_notifies(config_path: Path, tmp_path: Path):
    """Empty sprint → no selected identity → nothing added to the store."""
    cache_root = tmp_path / "cache"  # empty cache
    store = HiddenStore(tmp_path / "hidden.yaml")
    app = DashboardApp(
        config_path=config_path, cache_root=cache_root, hidden_store=store
    )
    async with app.run_test():
        await app.action_hide_selected()
        assert app.hidden_store.all() == set()


def test_hidden_persists(tmp_path: Path):
    path = tmp_path / "hidden.yaml"
    a = HiddenStore(path)
    a.add("canonical/microceph#pr#421")
    b = HiddenStore(path)
    assert "canonical/microceph#pr#421" in b.all()


@pytest.mark.asyncio
async def test_unhide_restores(config_path: Path, tmp_path: Path):
    cache_root = tmp_path / "cache"
    _seed_sprint(cache_root)
    store = HiddenStore(tmp_path / "hidden.yaml")
    app = DashboardApp(
        config_path=config_path, cache_root=cache_root, hidden_store=store
    )
    async with app.run_test():
        app.hidden_store.add("CEPH-1")
        assert "CEPH-1" in app.hidden_store.all()
        app._unhide("CEPH-1")
        assert "CEPH-1" not in app.hidden_store.all()


def test_modal_index_to_id_mapping():
    """The sorted-list index maps back to the real identity string."""
    ids = {"CEPH-2", "CEPH-1", "canonical/microceph#pr#421"}
    captured: list[str] = []
    modal = HiddenModal(ids, captured.append)
    # sorted(ids) == ['CEPH-1', 'CEPH-2', 'canonical/microceph#pr#421']
    assert modal.id_at(0) == "CEPH-1"
    assert modal.id_at(1) == "CEPH-2"
    assert modal.id_at(2) == "canonical/microceph#pr#421"
    assert modal.id_at(None) is None
    assert modal.id_at(99) is None


def test_safe_id_strips_illegal_chars():
    """Identity strings with / and # must yield a valid Textual widget id."""
    sid = _safe_id("canonical/microceph#pr#421")
    assert "/" not in sid and "#" not in sid
    assert sid[0].isalpha()


@pytest.mark.asyncio
async def test_modal_push_does_not_crash(config_path: Path, tmp_path: Path):
    cache_root = tmp_path / "cache"
    store = HiddenStore(tmp_path / "hidden.yaml")
    app = DashboardApp(
        config_path=config_path, cache_root=cache_root, hidden_store=store
    )
    async with app.run_test():
        modal = HiddenModal({"CEPH-1"}, lambda i: None)
        await app.push_screen(modal)
        # The CSS selector HiddenModal > #hidden-modal must match the composed
        # inner container; assert the id exists so a selector typo is caught.
        modal.query_one("#hidden-modal")
        await app.pop_screen()


@pytest.mark.asyncio
async def test_modal_empty_push_does_not_crash(config_path: Path, tmp_path: Path):
    cache_root = tmp_path / "cache"
    store = HiddenStore(tmp_path / "hidden.yaml")
    app = DashboardApp(
        config_path=config_path, cache_root=cache_root, hidden_store=store
    )
    async with app.run_test():
        await app.push_screen(HiddenModal(set(), lambda i: None))
        await app.pop_screen()


@pytest.mark.asyncio
async def test_hidden_command_opens_modal(config_path: Path, tmp_path: Path):
    cache_root = tmp_path / "cache"
    store = HiddenStore(tmp_path / "hidden.yaml")
    store.add("CEPH-1")
    app = DashboardApp(
        config_path=config_path, cache_root=cache_root, hidden_store=store
    )
    async with app.run_test() as pilot:
        # Drive the dispatch path directly for determinism.
        await app.on_input_submitted(
            type(
                "Evt",
                (),
                {
                    "input": app.cmdbar.query_one("#cmd-input"),
                    "value": ":hidden",
                },
            )()
        )
        await pilot.pause()
        assert isinstance(app.screen, HiddenModal)
