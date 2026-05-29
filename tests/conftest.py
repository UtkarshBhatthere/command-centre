from __future__ import annotations

import json
from pathlib import Path

import pytest

from command_centre.config import Config, GithubConfig, JiraConfig, UiConfig


FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixture_json():
    def _load(name: str) -> dict:
        return json.loads((FIXTURES / name).read_text())
    return _load


@pytest.fixture
def sample_config() -> Config:
    return Config(
        jira=JiraConfig(
            project_key="CEPH",
            board_id=1234,
            epics_jql="project = CEPH AND issuetype = Epic",
        ),
        github=GithubConfig(repos=["canonical/microceph"]),
        ui=UiConfig(),
    )
