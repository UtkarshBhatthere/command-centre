"""Deterministic cache-seeding tool for offline / screenshot runs.

Usage:
    python -m tools.seed_cache <cache_root>

The seed() function writes fixed, realistic fixture data so the TUI can be
booted offline and reproducibly.
"""

from __future__ import annotations

import sys
from pathlib import Path


def seed(cache_root: Path) -> None:
    """Populate *cache_root* with fixed fixture data via the real Cache class."""
    # Append src/ to sys.path so we can import command_centre without install.
    _add_src_to_path()

    from command_centre.cache import Cache
    from command_centre.sources.github import repo_cache_key

    cache = Cache(cache_root)

    # ── sprint ────────────────────────────────────────────────────────────────
    sprint_payload = {
        "active_sprint_id": 33836,
        "sprint_name": "Pulse 2026.11",
        "tickets": [
            {
                "key": "CEPH-1421",
                "summary": "rbd: fix mirroring state machine under network partition",
                "status": "In Progress",
                "status_category": "indeterminate",
                "priority": "High",
                "story_points": 5.0,
                "epic_key": "CEPH-980",
                "url": "https://warthogs.atlassian.net/browse/CEPH-1421",
            },
            {
                "key": "CEPH-1438",
                "summary": "ceph-exporter: expose per-pool latency histograms",
                "status": "In Review",
                "status_category": "indeterminate",
                "priority": "Medium",
                "story_points": None,
                "epic_key": None,
                "url": "https://warthogs.atlassian.net/browse/CEPH-1438",
            },
            {
                "key": "CEPH-1452",
                "summary": "docs: update microceph snap upgrade runbook for Squid",
                "status": "To Do",
                "status_category": "new",
                "priority": "Low",
                "story_points": 2.0,
                "epic_key": "CEPH-980",
                "url": "https://warthogs.atlassian.net/browse/CEPH-1452",
            },
        ],
    }
    cache.save("sprint", sprint_payload)
    print(f"  wrote {cache._path('sprint')}")

    # ── epics ─────────────────────────────────────────────────────────────────
    epics_payload = {
        "epics": [
            {
                "key": "CEPH-980",
                "summary": "Ceph Squid GA readiness — microceph snap track",
                "status": "In Progress",
                "children_total": 18,
                "children_done": 12,
                "url": "https://warthogs.atlassian.net/browse/CEPH-980",
            },
            {
                "key": "CEPH-847",
                "summary": "RBD mirroring stretch-cluster support",
                "status": "To Do",
                "children_total": 9,
                "children_done": 3,
                "url": "https://warthogs.atlassian.net/browse/CEPH-847",
            },
            {
                "key": "CEPH-1100",
                "summary": "Telemetry dashboard for charm deployments",
                "status": "To Do",
                "children_total": 0,
                "children_done": 0,
                "url": "https://warthogs.atlassian.net/browse/CEPH-1100",
            },
        ]
    }
    cache.save("epics", epics_payload)
    print(f"  wrote {cache._path('epics')}")

    # ── repos ─────────────────────────────────────────────────────────────────
    microceph_key = repo_cache_key("canonical/microceph")
    microceph_payload = {
        "name": "canonical/microceph",
        "prs": [
            {
                "number": 412,
                "title": "snap: bump ceph to 18.2.4 (Squid)",
                "state": "OPEN",
                "is_draft": False,
                "author": "utkarsh2102",
                "role": "author",
                "review_decision": None,
                "url": "https://github.com/canonical/microceph/pull/412",
            },
            {
                "number": 405,
                "title": "ci: add rbd mirroring integration test",
                "state": "OPEN",
                "is_draft": True,
                "author": "lyz-code",
                "role": "reviewer",
                "review_decision": "REVIEW_REQUIRED",
                "url": "https://github.com/canonical/microceph/pull/405",
            },
        ],
        "issues": [
            {
                "number": 388,
                "title": "microceph.osd: OOM on small VM with 3 disks",
                "state": "open",
                "role": "assignee",
                "url": "https://github.com/canonical/microceph/issues/388",
            },
            {
                "number": 371,
                "title": "docs: clarify minimum hardware requirements for production",
                "state": "open",
                "role": "mentioned",
                "url": "https://github.com/canonical/microceph/issues/371",
            },
        ],
        "error": None,
    }
    cache.save(microceph_key, microceph_payload)
    print(f"  wrote {cache._path(microceph_key)}")

    ceph_charms_key = repo_cache_key("canonical/ceph-charms")
    ceph_charms_payload = {
        "name": "canonical/ceph-charms",
        "prs": [],
        "issues": [],
        "error": "gh: not authenticated",
    }
    cache.save(ceph_charms_key, ceph_charms_payload)
    print(f"  wrote {cache._path(ceph_charms_key)}")


def _add_src_to_path() -> None:
    """Add the project src/ directory to sys.path if needed."""
    here = Path(__file__).resolve().parent
    src = here.parent / "src"
    src_str = str(src)
    if src_str not in sys.path:
        sys.path.insert(0, src_str)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"usage: python -m tools.seed_cache <cache_root>", file=sys.stderr)
        sys.exit(1)

    cache_root = Path(sys.argv[1])
    print(f"Seeding cache at {cache_root} ...")
    seed(cache_root)
    print("Done.")
