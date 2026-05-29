from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx


_TIMEOUT = httpx.Timeout(15.0)


class JiraError(Exception):
    pass


@dataclass
class JiraCreds:
    base_url: str
    email: str
    token: str

    @classmethod
    def from_env(cls) -> JiraCreds:
        try:
            return cls(
                base_url=os.environ["JIRA_BASE_URL"].rstrip("/"),
                email=os.environ["JIRA_EMAIL"],
                token=os.environ["JIRA_API_TOKEN"],
            )
        except KeyError as e:
            raise JiraError(
                f"missing env var {e.args[0]}; source ~/.config/jira-env.sh first"
            ) from e


class JiraClient:
    def __init__(self, creds: JiraCreds) -> None:
        self.creds = creds


async def resolve_field_ids(
    client: httpx.AsyncClient, base_url: str
) -> dict[str, str]:
    """Return {'story_points': 'customfield_10016', 'epic_link': 'customfield_10014'}."""
    resp = await client.get(f"{base_url}/rest/api/3/field", timeout=_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    mapping: dict[str, str] = {}
    for f in data:
        name = f.get("name", "").lower()
        fid = f["id"]
        if name.startswith("story point") and "story_points" not in mapping:
            mapping["story_points"] = fid
        elif name == "epic link" and "epic_link" not in mapping:
            mapping["epic_link"] = fid
    return mapping


class JiraSource:
    name = "jira"

    def __init__(
        self,
        board_id: int,
        project_key: str,
        epics_jql: str,
        cache,
        creds: JiraCreds | None = None,
    ) -> None:
        self.board_id = board_id
        self.project_key = project_key
        self.epics_jql = epics_jql
        self.cache = cache
        self.creds = creds or JiraCreds.from_env()
        self._fields: dict[str, str] | None = None

    def _auth(self) -> tuple[str, str]:
        return (self.creds.email, self.creds.token)

    async def _ensure_fields(self, client: httpx.AsyncClient) -> dict[str, str]:
        if self._fields is None:
            self._fields = await resolve_field_ids(client, self.creds.base_url)
        return self._fields

    async def fetch_sprint(self) -> dict[str, Any]:
        async with httpx.AsyncClient(auth=self._auth(), timeout=_TIMEOUT) as client:
            fields = await self._ensure_fields(client)
            sprint = await self._active_sprint(client)
            if sprint is None:
                payload = {
                    "active_sprint_id": None,
                    "sprint_name": None,
                    "tickets": [],
                }
                self.cache.save("sprint", payload)
                return payload

            tickets = await self._sprint_tickets(client, sprint["id"], fields)
            payload = {
                "active_sprint_id": sprint["id"],
                "sprint_name": sprint["name"],
                "tickets": tickets,
            }
            self.cache.save("sprint", payload)
            return payload

    async def _active_sprint(self, client: httpx.AsyncClient) -> dict | None:
        url = f"{self.creds.base_url}/rest/agile/1.0/board/{self.board_id}/sprint"
        resp = await client.get(url, params={"state": "active"})
        resp.raise_for_status()
        values = resp.json().get("values", [])
        return values[0] if values else None

    async def _sprint_tickets(
        self, client: httpx.AsyncClient, sprint_id: int, fields: dict[str, str]
    ) -> list[dict]:
        sp_field = fields.get("story_points")
        epic_field = fields.get("epic_link")
        wanted = ["summary", "status", "priority"]
        if sp_field:
            wanted.append(sp_field)
        if epic_field:
            wanted.append(epic_field)
        url = f"{self.creds.base_url}/rest/agile/1.0/sprint/{sprint_id}/issue"
        resp = await client.get(
            url,
            params={
                "jql": "assignee = currentUser()",
                "fields": ",".join(wanted),
            },
        )
        resp.raise_for_status()
        out: list[dict] = []
        for issue in resp.json().get("issues", []):
            f = issue["fields"]
            status = f.get("status") or {}
            cat = (status.get("statusCategory") or {}).get("key", "")
            priority = (f.get("priority") or {}).get("name", "")
            sp = f.get(sp_field) if sp_field else None
            epic_key = f.get(epic_field) if epic_field else None
            out.append(
                {
                    "key": issue["key"],
                    "summary": f.get("summary", ""),
                    "status": status.get("name", ""),
                    "status_category": cat,
                    "priority": priority,
                    "story_points": sp,
                    "epic_key": epic_key,
                    "url": f"{self.creds.base_url}/browse/{issue['key']}",
                }
            )
        return out

    async def fetch_epics(self) -> dict[str, Any]:
        async with httpx.AsyncClient(auth=self._auth(), timeout=_TIMEOUT) as client:
            url = f"{self.creds.base_url}/rest/api/3/search/jql"
            resp = await client.post(
                url, json={"jql": self.epics_jql, "fields": ["summary", "status"]}
            )
            resp.raise_for_status()
            epic_issues = resp.json().get("issues", [])

            epics: list[dict] = []
            for issue in epic_issues:
                fields = issue["fields"]
                children_resp = await client.post(
                    url,
                    json={
                        "jql": f"parent = {issue['key']}",
                        "fields": ["status"],
                    },
                )
                children_resp.raise_for_status()
                children = children_resp.json().get("issues", [])
                done = sum(
                    1
                    for c in children
                    if (((c.get("fields") or {}).get("status") or {}).get(
                        "statusCategory"
                    ) or {}).get("key")
                    == "done"
                )
                epics.append(
                    {
                        "key": issue["key"],
                        "summary": fields.get("summary", ""),
                        "status": (fields.get("status") or {}).get("name", ""),
                        "children_total": len(children),
                        "children_done": done,
                        "url": f"{self.creds.base_url}/browse/{issue['key']}",
                    }
                )

            payload = {"epics": epics}
            self.cache.save("epics", payload)
            return payload
