from __future__ import annotations

import asyncio
import json
from typing import Any

from command_centre.checks import checks_state, normalize_check


_REPO_KEY_SEP = "__"


def repo_cache_key(repo: str) -> str:
    owner, name = repo.split("/", 1)
    return f"repos/{owner}{_REPO_KEY_SEP}{name}"


def derive_primary_state(pr: dict) -> str:
    """Roll a PR dict's signal fields into a single primary state (priority order).

    Reads is_draft, checks_state, review_decision, review_requested_of_me.
    Returns one of: draft, failing, action, running, ready, open.
    """
    if pr.get("is_draft"):
        return "draft"
    if pr.get("checks_state") == "failing":
        return "failing"
    if pr.get("review_decision") == "CHANGES_REQUESTED" or pr.get("review_requested_of_me"):
        return "action"
    if pr.get("checks_state") == "running":
        return "running"
    if pr.get("checks_state") == "passing":
        return "ready"
    return "open"


def mark_new_activity(prev_items: list[dict], fresh_items: list[dict]) -> None:
    """Set new_activity on each fresh item by diffing comment_count vs prev cache.

    Works for both PRs and issues (any dict with number + comment_count).
    Mutates fresh_items in place. An item's new_activity flips True only when
    it was seen in the previous refresh AND its comment_count grew. First-ever
    sightings (number absent from prev) stay False. Items dropped from fresh
    are simply ignored.
    """
    prev_counts = {it["number"]: it.get("comment_count", 0) for it in prev_items}
    for item in fresh_items:
        prev_c = prev_counts.get(item["number"])
        item["new_activity"] = prev_c is not None and item["comment_count"] > prev_c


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
            "--json",
            "number,title,isDraft,author,reviewDecision,reviewRequests,"
            "statusCheckRollup,comments,mergeable,additions,deletions,"
            "changedFiles,labels,latestReviews,createdAt,updatedAt,"
            "headRefName,url",
        ))
        issue_task = asyncio.create_task(self._gh_json(
            "issue", "list", "--repo", repo,
            "--search", "involves:@me state:open",
            "--json", "number,title,author,assignees,url,createdAt,updatedAt,comments",
        ))
        try:
            pr_raw, issue_raw = await asyncio.gather(pr_task, issue_task)
        except _GhError as e:
            payload = {"name": repo, "prs": [], "issues": [], "error": str(e)}
            self.cache.save(repo_cache_key(repo), payload)
            return payload

        prev = self.cache.load(repo_cache_key(repo))
        prs = [pr for p in pr_raw if (pr := self._to_pr(p)) is not None]
        mark_new_activity((prev or {}).get("prs", []), prs)
        issues = [issue for i in issue_raw if (issue := self._to_issue(i)) is not None]
        mark_new_activity((prev or {}).get("issues", []), issues)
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

    def _to_pr(self, p: dict) -> dict | None:
        author = (p.get("author") or {}).get("login", "")
        review_requested_logins = [
            r.get("login") for r in p.get("reviewRequests", [])
        ]
        is_author = author == self.viewer_login
        is_review_requested = self.viewer_login in review_requested_logins
        if not is_author and not is_review_requested:
            return None
        role = "author" if is_author else "reviewer"
        _comments = p.get("comments") or []
        pr = {
            "number": p["number"],
            "title": p["title"],
            "state": "OPEN",
            "is_draft": p.get("isDraft", False),
            "author": author,
            "role": role,
            "review_decision": p.get("reviewDecision"),
            "url": p["url"],
            "checks_state": checks_state(
                [normalize_check(c) for c in p.get("statusCheckRollup", [])]
            ),
            "comment_count": len(_comments),
            "mergeable": p.get("mergeable", "UNKNOWN"),
            "review_requested_of_me": is_review_requested,
            "new_activity": False,
            # Rich card metadata
            "additions": p.get("additions", 0),
            "deletions": p.get("deletions", 0),
            "changed_files": p.get("changedFiles", 0),
            "created_at": p.get("createdAt", ""),
            "updated_at": p.get("updatedAt", ""),
            "head_ref": p.get("headRefName", ""),
            "labels": [l.get("name", "") for l in p.get("labels") or []],
            "last_comment": (
                {
                    "login": (_comments[-1].get("author") or {}).get("login", ""),
                    "created_at": _comments[-1].get("createdAt", ""),
                }
                if _comments else None
            ),
            "reviewers": [
                {
                    "login": (r.get("author") or {}).get("login", ""),
                    "state": r.get("state", ""),
                }
                for r in (p.get("latestReviews") or [])
            ],
        }
        pr["primary_state"] = derive_primary_state(pr)
        return pr

    def _to_issue(self, i: dict) -> dict | None:
        author = (i.get("author") or {}).get("login", "")
        assignees = [a.get("login") for a in i.get("assignees", [])]
        if author == self.viewer_login:
            role = "author"
        elif self.viewer_login in assignees:
            role = "assignee"
        else:
            return None
        comments = i.get("comments") or []
        return {
            "number": i["number"],
            "title": i["title"],
            "state": "open",
            "role": role,
            "url": i["url"],
            "author": author,
            "created_at": i.get("createdAt", ""),
            "updated_at": i.get("updatedAt", ""),
            "comment_count": len(comments),
            "last_comment": (
                {
                    "login": (comments[-1].get("author") or {}).get("login", ""),
                    "created_at": comments[-1].get("createdAt", ""),
                }
                if comments else None
            ),
            "new_activity": False,
        }


class _GhError(Exception):
    pass
