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
async def test_resolve_field_ids_story_point_estimate():
    fields = [
        {"id": "customfield_10026", "name": "Story point estimate"},
        {"id": "customfield_10014", "name": "Epic Link"},
    ]
    respx.get(f"{BASE}/rest/api/3/field").mock(
        return_value=httpx.Response(200, json=fields)
    )
    async with httpx.AsyncClient() as client:
        mapping = await resolve_field_ids(client, BASE)
    assert mapping["story_points"] == "customfield_10026"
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


@pytest.mark.asyncio
@respx.mock
async def test_fetch_epics_with_progress(fixture_json, tmp_path):
    respx.get(f"{BASE}/rest/api/3/field").mock(
        return_value=httpx.Response(200, json=fixture_json("jira_fields.json"))
    )
    respx.post(f"{BASE}/rest/api/3/search/jql").mock(
        side_effect=[
            httpx.Response(200, json=fixture_json("jira_epics.json")),
            # Children of CEPH-1100: 2 done out of 3.
            httpx.Response(
                200,
                json={
                    "issues": [
                        {"fields": {"status": {"statusCategory": {"key": "done"}}}},
                        {"fields": {"status": {"statusCategory": {"key": "done"}}}},
                        {"fields": {"status": {"statusCategory": {"key": "indeterminate"}}}},
                    ]
                },
            ),
            # Children of CEPH-1101: 0 done out of 1.
            httpx.Response(
                200,
                json={
                    "issues": [
                        {"fields": {"status": {"statusCategory": {"key": "new"}}}},
                    ]
                },
            ),
        ]
    )

    from command_centre.cache import Cache
    from command_centre.sources.jira import JiraSource

    source = JiraSource(
        board_id=1234,
        project_key="CEPH",
        epics_jql="project = CEPH AND issuetype = Epic",
        cache=Cache(tmp_path),
    )
    payload = await source.fetch_epics()
    assert [e["key"] for e in payload["epics"]] == ["CEPH-1100", "CEPH-1101"]
    e0 = payload["epics"][0]
    assert e0["children_total"] == 3 and e0["children_done"] == 2
    e1 = payload["epics"][1]
    assert e1["children_total"] == 1 and e1["children_done"] == 0
