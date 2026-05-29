from __future__ import annotations

from pathlib import Path

from command_centre.hidden_store import HiddenStore


def test_load_missing_returns_empty(tmp_path: Path):
    store = HiddenStore(tmp_path / "hidden.yaml")
    assert store.all() == set()


def test_add_persists_and_in_all(tmp_path: Path):
    path = tmp_path / "hidden.yaml"
    store = HiddenStore(path)
    store.add("CEPH-1234")
    assert "CEPH-1234" in store.all()
    assert path.exists()


def test_remove_discards(tmp_path: Path):
    store = HiddenStore(tmp_path / "hidden.yaml")
    store.add("CEPH-1234")
    store.remove("CEPH-1234")
    assert "CEPH-1234" not in store.all()


def test_remove_missing_is_noop(tmp_path: Path):
    store = HiddenStore(tmp_path / "hidden.yaml")
    store.remove("CEPH-9999")  # not present → no error
    assert store.all() == set()


def test_roundtrip_across_instances(tmp_path: Path):
    path = tmp_path / "hidden.yaml"
    a = HiddenStore(path)
    a.add("CEPH-1234")
    a.add("canonical/microceph#pr#421")
    b = HiddenStore(path)
    assert b.all() == {"CEPH-1234", "canonical/microceph#pr#421"}


def test_add_idempotent_set_semantics(tmp_path: Path):
    store = HiddenStore(tmp_path / "hidden.yaml")
    store.add("CEPH-1234")
    store.add("CEPH-1234")
    assert store.all() == {"CEPH-1234"}


def test_all_returns_copy(tmp_path: Path):
    store = HiddenStore(tmp_path / "hidden.yaml")
    store.add("CEPH-1234")
    snapshot = store.all()
    snapshot.add("CEPH-EXTRA")
    assert "CEPH-EXTRA" not in store.all()


def test_missing_parent_dir_is_created(tmp_path: Path):
    path = tmp_path / "nested" / "dir" / "hidden.yaml"
    store = HiddenStore(path)
    store.add("CEPH-1")
    assert path.exists()


def test_persisted_list_is_sorted(tmp_path: Path):
    path = tmp_path / "hidden.yaml"
    store = HiddenStore(path)
    store.add("CEPH-9")
    store.add("CEPH-1")
    store.add("canonical/microceph#issue#3")
    text = path.read_text()
    # ids must be written in sorted order for determinism.
    idx_issue = text.index("canonical/microceph#issue#3")
    idx_ceph1 = text.index("CEPH-1")
    idx_ceph9 = text.index("CEPH-9")
    assert idx_ceph1 < idx_ceph9 < idx_issue


def test_no_leftover_tmp_files(tmp_path: Path):
    store = HiddenStore(tmp_path / "hidden.yaml")
    store.add("CEPH-1")
    leftovers = list(tmp_path.glob("*.tmp"))
    assert leftovers == []
