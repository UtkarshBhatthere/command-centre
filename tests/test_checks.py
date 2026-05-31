from __future__ import annotations

import pytest

from command_centre.checks import normalize_check, checks_state


# ── normalize_check ────────────────────────────────────────────────────────────


def test_normalize_checkrun_success():
    c = {"__typename": "CheckRun", "name": "build", "status": "COMPLETED", "conclusion": "SUCCESS"}
    assert normalize_check(c) == {"name": "build", "status": "COMPLETED", "conclusion": "SUCCESS"}


def test_normalize_checkrun_in_progress():
    # conclusion is None (null from JSON) → must be coerced to ""
    c = {"__typename": "CheckRun", "name": "ci", "status": "IN_PROGRESS", "conclusion": None}
    result = normalize_check(c)
    assert result == {"name": "ci", "status": "IN_PROGRESS", "conclusion": ""}


def test_normalize_status_context_failure():
    c = {"__typename": "StatusContext", "context": "legacy-ci", "state": "FAILURE"}
    assert normalize_check(c) == {"name": "legacy-ci", "status": "COMPLETED", "conclusion": "FAILURE"}


def test_normalize_status_context_pending():
    c = {"__typename": "StatusContext", "context": "x", "state": "PENDING"}
    assert normalize_check(c) == {"name": "x", "status": "IN_PROGRESS", "conclusion": ""}


def test_normalize_no_typename_treated_as_status_context():
    # Shape detection via "context" key, no __typename
    c = {"context": "y", "state": "SUCCESS"}
    assert normalize_check(c) == {"name": "y", "status": "COMPLETED", "conclusion": "SUCCESS"}


def test_normalize_no_typename_pending_treated_as_status_context():
    c = {"context": "z", "state": "PENDING"}
    assert normalize_check(c) == {"name": "z", "status": "IN_PROGRESS", "conclusion": ""}


def test_normalize_checkrun_queued_null_conclusion():
    c = {"__typename": "CheckRun", "name": "lint", "status": "QUEUED", "conclusion": None}
    assert normalize_check(c) == {"name": "lint", "status": "QUEUED", "conclusion": ""}


# ── checks_state ───────────────────────────────────────────────────────────────


def test_checks_state_empty():
    assert checks_state([]) == "none"


def test_checks_state_one_in_progress():
    checks = [{"name": "ci", "status": "IN_PROGRESS", "conclusion": ""}]
    assert checks_state(checks) == "running"


def test_checks_state_one_queued():
    checks = [{"name": "ci", "status": "QUEUED", "conclusion": ""}]
    assert checks_state(checks) == "running"


def test_checks_state_failure_and_success():
    checks = [
        {"name": "unit", "status": "COMPLETED", "conclusion": "FAILURE"},
        {"name": "lint", "status": "COMPLETED", "conclusion": "SUCCESS"},
    ]
    assert checks_state(checks) == "failing"


def test_checks_state_all_success():
    checks = [
        {"name": "unit", "status": "COMPLETED", "conclusion": "SUCCESS"},
        {"name": "lint", "status": "COMPLETED", "conclusion": "SUCCESS"},
    ]
    assert checks_state(checks) == "passing"


def test_checks_state_running_takes_precedence_over_failure():
    # A running check + a concluded failure → "running" (running checked first)
    checks = [
        {"name": "build", "status": "IN_PROGRESS", "conclusion": ""},
        {"name": "lint", "status": "COMPLETED", "conclusion": "FAILURE"},
    ]
    assert checks_state(checks) == "running"


def test_checks_state_status_context_failure_normalized():
    # After normalization, StatusContext FAILURE → status COMPLETED, conclusion FAILURE
    checks = [{"name": "legacy-ci", "status": "COMPLETED", "conclusion": "FAILURE"}]
    assert checks_state(checks) == "failing"


def test_checks_state_cancelled_is_failing():
    checks = [{"name": "deploy", "status": "COMPLETED", "conclusion": "CANCELLED"}]
    assert checks_state(checks) == "failing"


def test_checks_state_timed_out_is_failing():
    checks = [{"name": "e2e", "status": "COMPLETED", "conclusion": "TIMED_OUT"}]
    assert checks_state(checks) == "failing"
