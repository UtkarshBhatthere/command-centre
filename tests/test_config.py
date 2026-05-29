from pathlib import Path

import pytest

from command_centre.config import Config, ConfigError, load_config, save_config


VALID_YAML = """\
jira:
  project_key: CEPH
  board_id: 1234
  epics_jql: 'project = CEPH AND issuetype = Epic'
github:
  repos:
    - canonical/microceph
    - canonical/ceph-csi-operator
ui:
  default_tab: sprint
  detail_pane: right
  refresh_key: r
  quit_key: q
"""


def test_load_valid_config(tmp_path: Path):
    p = tmp_path / "config.yaml"
    p.write_text(VALID_YAML)
    cfg = load_config(p)
    assert cfg.jira.project_key == "CEPH"
    assert cfg.jira.board_id == 1234
    assert cfg.github.repos == ["canonical/microceph", "canonical/ceph-csi-operator"]
    assert cfg.ui.default_tab == "sprint"


def test_load_missing_file_raises(tmp_path: Path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "missing.yaml")


def test_load_invalid_board_id_raises(tmp_path: Path):
    p = tmp_path / "config.yaml"
    p.write_text(VALID_YAML.replace("board_id: 1234", "board_id: abc"))
    with pytest.raises(ConfigError, match="board_id"):
        load_config(p)


def test_load_invalid_repo_format_raises(tmp_path: Path):
    p = tmp_path / "config.yaml"
    bad = VALID_YAML.replace("- canonical/microceph", "- not-a-repo")
    p.write_text(bad)
    with pytest.raises(ConfigError, match="repo"):
        load_config(p)


def test_save_preserves_comments(tmp_path: Path):
    p = tmp_path / "config.yaml"
    p.write_text("""\
jira:
  project_key: CEPH  # ceph board
  board_id: 1234
  epics_jql: 'project = CEPH'
github:
  repos:
    - canonical/microceph
ui:
  default_tab: sprint
  detail_pane: right
  refresh_key: r
  quit_key: q
""")
    cfg = load_config(p)
    cfg.github.repos.append("canonical/ceph-csi-operator")
    save_config(p, cfg)
    text = p.read_text()
    assert "# ceph board" in text
    assert "ceph-csi-operator" in text


def test_invalid_default_tab_raises(tmp_path: Path):
    p = tmp_path / "config.yaml"
    p.write_text(VALID_YAML.replace("default_tab: sprint", "default_tab: bogus"))
    with pytest.raises(ConfigError, match="default_tab"):
        load_config(p)
