from __future__ import annotations

import asyncio
import json
from typing import Any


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
        "checks": [
            {"name": c.get("name", ""), "conclusion": c.get("conclusion", "")}
            for c in data.get("statusCheckRollup", [])
        ],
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
