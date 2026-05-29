from __future__ import annotations

import os

import httpx
import pytest
import respx

from command_centre.sources.jira import JiraClient, resolve_field_ids


BASE = "https://example.atlassian.net"


@pytest.fixture(autouse=True)
def jira_env(monkeypatch):
    monkeypatch.setenv("JIRA_BASE_URL", BASE)
    monkeypatch.setenv("JIRA_EMAIL", "u@example.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "tok")


@pytest.mark.asyncio
@respx.mock
async def test_resolve_field_ids(fixture_json):
    respx.get(f"{BASE}/rest/api/3/field").mock(
        return_value=httpx.Response(200, json=fixture_json("jira_fields.json"))
    )
    async with httpx.AsyncClient() as client:
        mapping = await resolve_field_ids(client, BASE)
    assert mapping["story_points"] == "customfield_10016"
    assert mapping["epic_link"] == "customfield_10014"


@pytest.mark.asyncio
@respx.mock
async def test_fetch_active_sprint_tickets(fixture_json, tmp_path):
    respx.get(f"{BASE}/rest/api/3/field").mock(
        return_value=httpx.Response(200, json=fixture_json("jira_fields.json"))
    )
    respx.get(f"{BASE}/rest/agile/1.0/board/1234/sprint").mock(
        return_value=httpx.Response(
            200, json={"values": [{"id": 99, "name": "CEPH Sprint 47"}]}
        )
    )
    respx.get(f"{BASE}/rest/agile/1.0/sprint/99/issue").mock(
        return_value=httpx.Response(200, json=fixture_json("jira_sprint.json"))
    )

    from command_centre.cache import Cache
    from command_centre.sources.jira import JiraSource

    cache = Cache(tmp_path)
    source = JiraSource(board_id=1234, project_key="CEPH", epics_jql="x", cache=cache)
    payload = await source.fetch_sprint()
    assert payload["active_sprint_id"] == 99
    assert payload["sprint_name"] == "CEPH Sprint 47"
    keys = [t["key"] for t in payload["tickets"]]
    assert keys == ["CEPH-1234", "CEPH-1240"]
    first = payload["tickets"][0]
    assert first["story_points"] == 3.0
    assert first["epic_key"] == "CEPH-1100"
    assert first["status_category"] == "indeterminate"
    # Cache written.
    assert cache.load("sprint") is not None


@pytest.mark.asyncio
@respx.mock
async def test_fetch_sprint_no_active(fixture_json, tmp_path):
    respx.get(f"{BASE}/rest/api/3/field").mock(
        return_value=httpx.Response(200, json=fixture_json("jira_fields.json"))
    )
    respx.get(f"{BASE}/rest/agile/1.0/board/1234/sprint").mock(
        return_value=httpx.Response(200, json={"values": []})
    )
    from command_centre.cache import Cache
    from command_centre.sources.jira import JiraSource

    source = JiraSource(
        board_id=1234, project_key="CEPH", epics_jql="x", cache=Cache(tmp_path)
    )
    payload = await source.fetch_sprint()
    assert payload["active_sprint_id"] is None
    assert payload["tickets"] == []
