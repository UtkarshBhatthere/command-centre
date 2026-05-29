"""Headless pilot-driver for the command-centre TUI.

Boots the real DashboardApp against a seeded cache, drives a named flow
via Textual's Pilot, and writes SVG screenshots + a result JSON.

Never raises — all exceptions are captured into the result dict so the
calling harness sees crashes as data.

Usage:
    python -m tools.pilot_driver <flow> [--config PATH] [--cache PATH] [--out PATH]

Flows: boot, tabs, nav, refresh, detail, all
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path


# ── path bootstrap ──────────────────────────────────────────────────────────

def _add_src_to_path() -> None:
    here = Path(__file__).resolve().parent
    src = here.parent / "src"
    src_str = str(src)
    if src_str not in sys.path:
        sys.path.insert(0, src_str)


_add_src_to_path()

# ── _viewer_login shim ──────────────────────────────────────────────────────
# Patch before importing app.py so the module-level function is replaced and
# `DashboardApp.__init__` picks up the stub.  This avoids the 5-second `gh`
# subprocess timeout when gh is absent or slow.

def _fast_viewer_login() -> str:
    """Return GH_USER env (set to 'testuser' by default) without calling gh."""
    return os.environ.get("GH_USER", "testuser")


# Ensure GH_USER is set so the real _viewer_login also fast-paths if our patch
# is somehow bypassed.
os.environ.setdefault("GH_USER", "testuser")

# Jira env vars required by JiraCreds.from_env() at DashboardApp construction.
# Fake values — no live Jira calls are made by the driver (only refresh flow
# stubs them out, and even there the stub prevents actual network IO).
os.environ.setdefault("JIRA_BASE_URL", "https://example.atlassian.net")
os.environ.setdefault("JIRA_EMAIL", "pilot@example.com")
os.environ.setdefault("JIRA_API_TOKEN", "fake-token-for-pilot")

# Import the module then overwrite the module-level name *and* rebind in
# command_centre.app so that DashboardApp.__init__ calls our stub.
import command_centre.app as _app_module  # noqa: E402  (after path setup)
_app_module._viewer_login = _fast_viewer_login  # type: ignore[attr-defined]

from command_centre.app import DashboardApp  # noqa: E402
from textual.widgets import TabbedContent, DataTable  # noqa: E402


# ── temp config ─────────────────────────────────────────────────────────────

_TEMP_CONFIG_YAML = """\
jira:
  project_key: CEPH
  board_id: 510
  epics_jql: 'project = CEPH AND issuetype = Epic'
github:
  repos:
    - canonical/microceph
    - canonical/ceph-charms
ui:
  default_tab: sprint
  detail_pane: right
  refresh_key: r
  quit_key: q
"""


def _write_temp_config(dir_: Path) -> Path:
    p = dir_ / "config.yaml"
    p.write_text(_TEMP_CONFIG_YAML)
    return p


# ── seed helper ─────────────────────────────────────────────────────────────

def _ensure_seeded_cache(cache_root: Path) -> None:
    from tools.seed_cache import seed
    seed(cache_root)


# ── screenshot helper ────────────────────────────────────────────────────────

def _save_svg(app: DashboardApp, out_dir: Path, name: str) -> Path:
    """Export SVG from app and write to out_dir/name.  Returns Path."""
    svg = app.export_screenshot()
    dest = out_dir / name
    dest.write_text(svg)
    return dest


# ── individual flows ─────────────────────────────────────────────────────────

async def flow_boot(config_path: Path, cache_root: Path, out_dir: Path) -> dict:
    states: list[dict] = []
    screenshots: list[str] = []
    try:
        app = DashboardApp(config_path=config_path, cache_root=cache_root)
        async with app.run_test() as pilot:
            await pilot.pause()
            active = app.query_one(TabbedContent).active
            assert active == "sprint", f"expected 'sprint', got {active!r}"
            p = _save_svg(app, out_dir, "boot.svg")
            screenshots.append(str(p))
            states.append({"active_tab": active})
        return {"flow": "boot", "ok": True, "states": states, "screenshots": screenshots, "error": None}
    except Exception:
        return {
            "flow": "boot",
            "ok": False,
            "states": states,
            "screenshots": screenshots,
            "error": traceback.format_exc(),
        }


async def flow_tabs(config_path: Path, cache_root: Path, out_dir: Path) -> dict:
    states: list[dict] = []
    screenshots: list[str] = []
    tab_map = [("1", "sprint", "tab_sprint.svg"), ("2", "epics", "tab_epics.svg"), ("3", "repository", "tab_repository.svg")]
    try:
        app = DashboardApp(config_path=config_path, cache_root=cache_root)
        async with app.run_test() as pilot:
            await pilot.pause()
            for key, expected_id, svg_name in tab_map:
                await pilot.press(key)
                await pilot.pause()
                active = app.query_one(TabbedContent).active
                p = _save_svg(app, out_dir, svg_name)
                screenshots.append(str(p))
                states.append({"key_pressed": key, "active_tab": active, "expected": expected_id})
        return {"flow": "tabs", "ok": True, "states": states, "screenshots": screenshots, "error": None}
    except Exception:
        return {
            "flow": "tabs",
            "ok": False,
            "states": states,
            "screenshots": screenshots,
            "error": traceback.format_exc(),
        }


async def flow_nav(config_path: Path, cache_root: Path, out_dir: Path) -> dict:
    states: list[dict] = []
    screenshots: list[str] = []
    try:
        app = DashboardApp(config_path=config_path, cache_root=cache_root)
        async with app.run_test() as pilot:
            await pilot.pause()
            # Ensure we're on sprint tab
            await pilot.press("1")
            await pilot.pause()

            focused_type = type(app.focused).__name__

            # Grab the DataTable
            table = app.query_one(DataTable)
            row_before = table.cursor_coordinate.row

            await pilot.press("down")
            await pilot.pause()

            row_after = table.cursor_coordinate.row

            p = _save_svg(app, out_dir, "nav.svg")
            screenshots.append(str(p))
            states.append({
                "focused_widget_type": focused_type,
                "cursor_row_before": row_before,
                "cursor_row_after": row_after,
                "movement_detected": row_after > row_before,
            })

        movement = states[0]["movement_detected"] if states else False
        if not movement:
            # This is a real finding — report loudly but still ok=True since
            # no exception escaped; the state captures the finding.
            print("WARNING: nav flow detected NO cursor movement — arrow-key fix may be needed!")
        return {"flow": "nav", "ok": True, "states": states, "screenshots": screenshots, "error": None}
    except Exception:
        return {
            "flow": "nav",
            "ok": False,
            "states": states,
            "screenshots": screenshots,
            "error": traceback.format_exc(),
        }


async def flow_refresh(config_path: Path, cache_root: Path, out_dir: Path) -> dict:
    states: list[dict] = []
    screenshots: list[str] = []
    try:
        app = DashboardApp(config_path=config_path, cache_root=cache_root)
        async with app.run_test() as pilot:
            await pilot.pause()

            # Stub out the live-API calls BEFORE pressing r.
            # Pattern taken from tests/test_app_smoke.py::test_refresh_reentrancy_guard.
            jira_called = {"count": 0}
            github_called = {"count": 0}

            async def _fake_jira():
                jira_called["count"] += 1

            async def _fake_github():
                github_called["count"] += 1

            app._refresh_jira = _fake_jira   # type: ignore[method-assign]
            app._refresh_github = _fake_github  # type: ignore[method-assign]

            refreshing_before = app._refreshing
            await pilot.press("r")
            # Give the refresh coroutine time to complete
            await pilot.pause()
            await pilot.pause()
            refreshing_after = app._refreshing

            # Read status line text
            status_widget = app.query_one("#status-line")
            try:
                status_text = str(status_widget.renderable)
            except Exception:
                try:
                    status_text = str(status_widget.render())
                except Exception:
                    status_text = "<unreadable>"

            p = _save_svg(app, out_dir, "refresh.svg")
            screenshots.append(str(p))
            states.append({
                "refreshing_before_press": refreshing_before,
                "refreshing_after_complete": refreshing_after,
                "refreshing_reset_to_false": not refreshing_after,
                "jira_stub_called": jira_called["count"],
                "github_stub_called": github_called["count"],
                "status_line_text": status_text,
            })

        return {"flow": "refresh", "ok": True, "states": states, "screenshots": screenshots, "error": None}
    except Exception:
        return {
            "flow": "refresh",
            "ok": False,
            "states": states,
            "screenshots": screenshots,
            "error": traceback.format_exc(),
        }


async def flow_detail(config_path: Path, cache_root: Path, out_dir: Path) -> dict:
    states: list[dict] = []
    screenshots: list[str] = []
    try:
        app = DashboardApp(config_path=config_path, cache_root=cache_root)
        async with app.run_test() as pilot:
            await pilot.pause()
            # Ensure sprint tab active with cursor on row 0
            await pilot.press("1")
            await pilot.pause()

            table = app.query_one(DataTable)
            row_before = table.cursor_coordinate.row

            # Press enter to trigger row-selected → _open_detail_for_current
            # fetch_ticket_detail will fail offline; app handles it with show_error
            await pilot.press("enter")
            # Allow async detail fetch time to complete/fail
            await pilot.pause()
            await pilot.pause()

            p = _save_svg(app, out_dir, "detail.svg")
            screenshots.append(str(p))

            # Check that app is still alive (no unhandled exception)
            app_alive = True
            try:
                _ = app.query_one(TabbedContent).active
            except Exception:
                app_alive = False

            # Try to read detail pane content for diagnostics
            detail_content = "<unchecked>"
            try:
                from command_centre.widgets.detail import DetailPane
                detail = app.query_one(DetailPane)
                # Try common attributes
                detail_content = str(detail.query_one("Static").renderable)
            except Exception:
                detail_content = "<offline-error-expected>"

            states.append({
                "cursor_row_at_enter": row_before,
                "app_alive_after_enter": app_alive,
                "detail_content_note": "offline fetch expected to fail — app handles via show_error",
                "detail_content_sample": detail_content[:120],
            })

        return {"flow": "detail", "ok": True, "states": states, "screenshots": screenshots, "error": None}
    except Exception:
        return {
            "flow": "detail",
            "ok": False,
            "states": states,
            "screenshots": screenshots,
            "error": traceback.format_exc(),
        }


# ── flow dispatcher ───────────────────────────────────────────────────────────

FLOWS = {
    "boot": flow_boot,
    "tabs": flow_tabs,
    "nav": flow_nav,
    "refresh": flow_refresh,
    "detail": flow_detail,
}


def run_flow(flow: str, config_path: Path, cache_root: Path, out_dir: Path) -> dict:
    """Run a single named flow, return result dict.  Never raises."""
    if flow not in FLOWS:
        return {
            "flow": flow,
            "ok": False,
            "states": [],
            "screenshots": [],
            "error": f"unknown flow {flow!r}; valid: {sorted(FLOWS)}",
        }
    try:
        return asyncio.run(FLOWS[flow](config_path, cache_root, out_dir))
    except Exception:
        return {
            "flow": flow,
            "ok": False,
            "states": [],
            "screenshots": [],
            "error": traceback.format_exc(),
        }


# ── CLI ───────────────────────────────────────────────────────────────────────

def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Headless pilot driver for command-centre TUI")
    p.add_argument("flow", help="Flow to run: boot|tabs|nav|refresh|detail|all")
    p.add_argument("--config", type=Path, default=None, help="Path to config YAML")
    p.add_argument("--cache", type=Path, default=None, help="Path to cache root")
    p.add_argument("--out", type=Path, default=Path(".pilot-out"), help="Output directory")
    return p.parse_args()


def main() -> None:
    args = _parse_args()
    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    # Temp dirs for config/cache if not supplied
    _tmpdir = None

    config_path: Path = args.config
    cache_root: Path = args.cache

    if config_path is None or cache_root is None:
        _tmpdir = tempfile.mkdtemp(prefix="cc-pilot-")
        tmp = Path(_tmpdir)

    if config_path is None:
        config_path = _write_temp_config(tmp)

    if cache_root is None:
        cache_root = tmp / "cache"
        cache_root.mkdir(parents=True, exist_ok=True)
        print(f"Seeding cache at {cache_root} ...")
        _ensure_seeded_cache(cache_root)

    flows_to_run = list(FLOWS.keys()) if args.flow == "all" else [args.flow]

    results = []
    for flow_name in flows_to_run:
        result = run_flow(flow_name, config_path, cache_root, out_dir)
        results.append(result)
        n_screenshots = len(result.get("screenshots", []))
        err_summary = repr(result["error"])[:80] if result["error"] else "None"
        print(f"flow={flow_name} ok={result['ok']} screenshots={n_screenshots} error={err_summary}")

    # Write result.json
    payload = results if args.flow == "all" else results[0]
    result_path = out_dir / "result.json"
    result_path.write_text(json.dumps(payload, indent=2))
    print(f"result written to {result_path}")


if __name__ == "__main__":
    main()
