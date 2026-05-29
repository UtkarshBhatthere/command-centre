from pathlib import Path

import pytest

from command_centre.cache import Cache


def test_load_missing_returns_none(tmp_path: Path):
    c = Cache(tmp_path)
    assert c.load("sprint") is None


def test_save_then_load_roundtrip(tmp_path: Path):
    c = Cache(tmp_path)
    c.save("sprint", {"tickets": [{"key": "CEPH-1"}]})
    payload = c.load("sprint")
    assert payload is not None
    assert payload["tickets"] == [{"key": "CEPH-1"}]
    assert "fetched_at" in payload


def test_save_is_atomic(tmp_path: Path):
    c = Cache(tmp_path)
    c.save("sprint", {"tickets": []})
    # No leftover tmp files.
    leftovers = list(tmp_path.glob("*.tmp"))
    assert leftovers == []


def test_save_nested_repo_key(tmp_path: Path):
    c = Cache(tmp_path)
    c.save("repos/canonical__microceph", {"prs": [], "issues": []})
    assert (tmp_path / "repos" / "canonical__microceph.json").exists()
    payload = c.load("repos/canonical__microceph")
    assert payload is not None
    assert payload["prs"] == []


def test_age_seconds_returns_none_when_missing(tmp_path: Path):
    c = Cache(tmp_path)
    assert c.age_seconds("sprint") is None


def test_age_seconds_positive_after_save(tmp_path: Path):
    c = Cache(tmp_path)
    c.save("sprint", {"tickets": []})
    age = c.age_seconds("sprint")
    assert age is not None and age >= 0


def test_invalid_json_returns_none(tmp_path: Path):
    c = Cache(tmp_path)
    (tmp_path / "broken.json").write_text("{not json")
    assert c.load("broken") is None
