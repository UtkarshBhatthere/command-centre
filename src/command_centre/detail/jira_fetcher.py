from __future__ import annotations

from typing import Any

import httpx

from command_centre.sources.jira import JiraCreds


_TIMEOUT = httpx.Timeout(15.0)


def _adf_to_text(node: Any) -> str:
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(_adf_to_text(x) for x in node)
    if not isinstance(node, dict):
        return ""
    if node.get("type") == "text":
        return node.get("text", "")
    return _adf_to_text(node.get("content"))


async def fetch_ticket_detail(key: str) -> dict[str, Any]:
    creds = JiraCreds.from_env()
    async with httpx.AsyncClient(
        auth=(creds.email, creds.token), timeout=_TIMEOUT
    ) as client:
        issue_resp = await client.get(f"{creds.base_url}/rest/api/3/issue/{key}")
        issue_resp.raise_for_status()
        fields = issue_resp.json().get("fields", {})

        comments_resp = await client.get(
            f"{creds.base_url}/rest/api/3/issue/{key}/comment",
            params={"orderBy": "-created", "maxResults": 5},
        )
        comments_resp.raise_for_status()

        comments = []
        for c in comments_resp.json().get("comments", []):
            comments.append(
                {
                    "author": (c.get("author") or {}).get("displayName", ""),
                    "body": _adf_to_text(c.get("body")),
                    "created": c.get("created", ""),
                }
            )

        return {
            "key": key,
            "summary": fields.get("summary", ""),
            "status": (fields.get("status") or {}).get("name", ""),
            "description": _adf_to_text(fields.get("description")),
            "comments": comments,
        }
