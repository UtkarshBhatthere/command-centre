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
        if name == "story points" and "story_points" not in mapping:
            mapping["story_points"] = fid
        elif name == "epic link" and "epic_link" not in mapping:
            mapping["epic_link"] = fid
    return mapping
