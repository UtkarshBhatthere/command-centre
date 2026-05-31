from __future__ import annotations

from typing import Any

_FAILURE_CONCLUSIONS = {
    "FAILURE",
    "CANCELLED",
    "TIMED_OUT",
    "STARTUP_FAILURE",
    "ERROR",
    "ACTION_REQUIRED",
}

_RUNNING_STATUSES = {"IN_PROGRESS", "QUEUED"}


def normalize_check(c: dict[str, Any]) -> dict[str, str]:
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


def checks_state(checks: list[dict]) -> str:
    """Roll up a list of normalized checks into a single state string.

    Operates on already-normalized checks (list of {name, status, conclusion}).
    Returns one of: "none", "running", "failing", "passing".
    """
    if not checks:
        return "none"
    if any(c.get("status") in _RUNNING_STATUSES for c in checks):
        return "running"
    if any(c.get("conclusion") in _FAILURE_CONCLUSIONS for c in checks):
        return "failing"
    return "passing"
