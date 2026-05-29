from __future__ import annotations

import asyncio
import json
from typing import Any


_REPO_KEY_SEP = "__"


def repo_cache_key(repo: str) -> str:
    owner, name = repo.split("/", 1)
    return f"repos/{owner}{_REPO_KEY_SEP}{name}"


class GithubSource:
    name = "github"

    def __init__(self, repos: list[str], cache, viewer_login: str) -> None:
        self.repos = repos
        self.cache = cache
        self.viewer_login = viewer_login

    async def fetch(self) -> dict[str, Any]:
        results = await asyncio.gather(
            *(self._fetch_one(repo) for repo in self.repos)
        )
        payload = {"repos": results}
        return payload

    async def _fetch_one(self, repo: str) -> dict[str, Any]:
        pr_task = asyncio.create_task(self._gh_json(
            "pr", "list", "--repo", repo,
            "--search", "involves:@me state:open",
            "--json", "number,title,isDraft,author,reviewDecision,url",
        ))
        issue_task = asyncio.create_task(self._gh_json(
            "issue", "list", "--repo", repo,
            "--search", "involves:@me state:open",
            "--json", "number,title,author,assignees,url",
        ))
        try:
            pr_raw, issue_raw = await asyncio.gather(pr_task, issue_task)
        except _GhError as e:
            payload = {"name": repo, "prs": [], "issues": [], "error": str(e)}
            self.cache.save(repo_cache_key(repo), payload)
            return payload

        prs = [self._to_pr(p) for p in pr_raw]
        issues = [self._to_issue(i) for i in issue_raw]
        payload = {"name": repo, "prs": prs, "issues": issues, "error": None}
        self.cache.save(repo_cache_key(repo), payload)
        return payload

    async def _gh_json(self, *args: str) -> list[dict]:
        proc = await asyncio.create_subprocess_exec(
            "gh", *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise _GhError(stderr.decode().strip() or "gh failed")
        return json.loads(stdout or b"[]")

    def _to_pr(self, p: dict) -> dict:
        author = (p.get("author") or {}).get("login", "")
        role = "author" if author == self.viewer_login else "reviewer"
        return {
            "number": p["number"],
            "title": p["title"],
            "state": "OPEN",
            "is_draft": p.get("isDraft", False),
            "author": author,
            "role": role,
            "review_decision": p.get("reviewDecision"),
            "url": p["url"],
        }

    def _to_issue(self, i: dict) -> dict:
        author = (i.get("author") or {}).get("login", "")
        assignees = [a.get("login") for a in i.get("assignees", [])]
        if author == self.viewer_login:
            role = "author"
        elif self.viewer_login in assignees:
            role = "assignee"
        else:
            role = "mentioned"
        return {
            "number": i["number"],
            "title": i["title"],
            "state": "open",
            "role": role,
            "url": i["url"],
        }


class _GhError(Exception):
    pass
