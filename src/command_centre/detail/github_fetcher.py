from __future__ import annotations

import asyncio
import json
from typing import Any


def _normalize_check(c: dict[str, Any]) -> dict[str, str]:
    """Normalize a statusCheckRollup node into {name, status, conclusion}.

    Two node shapes appear:
      - CheckRun: has name/status/conclusion (conclusion may be null).
      - StatusContext (legacy): has context/state, no name/status/conclusion.
        state=="PENDING" → still running; else concluded with state as conclusion.
    """
    if c.get("__typename") == "StatusContext" or "context" in c:
        state = c.get("state", "") or ""
        if state == "PENDING":
            return {"name": c.get("context", ""), "status": "IN_PROGRESS", "conclusion": ""}
        return {"name": c.get("context", ""), "status": "COMPLETED", "conclusion": state}
    return {
        "name": c.get("name", "") or "",
        "status": c.get("status", "") or "",
        "conclusion": c.get("conclusion", "") or "",
    }


async def fetch_pr_detail(repo: str, number: int) -> dict[str, Any]:
    proc = await asyncio.create_subprocess_exec(
        "gh", "pr", "view", str(number),
        "--repo", repo,
        "--json", "body,state,reviews,statusCheckRollup",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        return {"error": stderr.decode().strip() or "gh failed"}
    data = json.loads(stdout)
    return {
        "body": data.get("body", ""),
        "state": data.get("state", ""),
        "reviews": [
            {"author": (r.get("author") or {}).get("login", ""), "state": r.get("state", "")}
            for r in data.get("reviews", [])
        ],
        "checks": [_normalize_check(c) for c in data.get("statusCheckRollup", [])],
    }


async def fetch_issue_detail(repo: str, number: int) -> dict[str, Any]:
    proc = await asyncio.create_subprocess_exec(
        "gh", "issue", "view", str(number),
        "--repo", repo,
        "--json", "body,state",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        return {"error": stderr.decode().strip() or "gh failed"}
    data = json.loads(stdout)
    return {"body": data.get("body", ""), "state": data.get("state", "")}
