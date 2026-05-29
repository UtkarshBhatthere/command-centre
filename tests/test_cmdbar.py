from __future__ import annotations

import pytest

from command_centre.widgets.cmdbar import ParsedCommand, parse_command


def test_parse_add_owner_repo():
    cmd = parse_command(":add canonical/microceph")
    assert cmd == ParsedCommand(verb="add", arg="canonical/microceph")


def test_parse_add_url():
    cmd = parse_command(":add https://github.com/canonical/microceph")
    assert cmd == ParsedCommand(verb="add", arg="canonical/microceph")


def test_parse_add_url_with_trailing_slash_or_path():
    cmd = parse_command(":add https://github.com/canonical/microceph/")
    assert cmd == ParsedCommand(verb="add", arg="canonical/microceph")
    cmd = parse_command(":add https://github.com/canonical/microceph/pull/42")
    assert cmd == ParsedCommand(verb="add", arg="canonical/microceph")


def test_parse_rm():
    cmd = parse_command(":rm canonical/microceph")
    assert cmd == ParsedCommand(verb="rm", arg="canonical/microceph")


def test_parse_refresh():
    cmd = parse_command(":refresh")
    assert cmd == ParsedCommand(verb="refresh", arg=None)


def test_parse_tab():
    cmd = parse_command(":tab epics")
    assert cmd == ParsedCommand(verb="tab", arg="epics")


def test_parse_hidden():
    assert parse_command(":hidden") == ParsedCommand(verb="hidden", arg=None)


def test_parse_quit():
    assert parse_command(":q") == ParsedCommand(verb="quit", arg=None)
    assert parse_command(":quit") == ParsedCommand(verb="quit", arg=None)


def test_parse_unknown_returns_none():
    assert parse_command(":bogus xyz") is None
    assert parse_command("no-colon") is None
