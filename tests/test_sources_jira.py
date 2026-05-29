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
