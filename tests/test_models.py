from command_centre.models import SprintTicket, Epic, PR, Issue, Repo, to_dict, from_dict


def test_sprint_ticket_roundtrip():
    t = SprintTicket(
        key="CEPH-1234",
        summary="microceph crashloop",
        status="In Progress",
        status_category="indeterminate",
        priority="High",
        story_points=3.0,
        epic_key="CEPH-1100",
        url="https://warthogs.atlassian.net/browse/CEPH-1234",
    )
    assert from_dict(SprintTicket, to_dict(t)) == t


def test_epic_roundtrip():
    e = Epic(
        key="CEPH-1100",
        summary="26.10 CSI scaling",
        status="In Progress",
        children_total=18,
        children_done=12,
        url="https://warthogs.atlassian.net/browse/CEPH-1100",
    )
    assert from_dict(Epic, to_dict(e)) == e


def test_pr_roundtrip():
    p = PR(
        number=421,
        title="fix crashloop",
        state="OPEN",
        is_draft=False,
        author="utkarshbhatt",
        role="author",
        review_decision="REVIEW_REQUIRED",
        url="https://github.com/canonical/microceph/pull/421",
    )
    assert from_dict(PR, to_dict(p)) == p


def test_issue_roundtrip():
    i = Issue(
        number=88,
        title="osd flap",
        state="open",
        role="assignee",
        url="https://github.com/canonical/microceph/issues/88",
    )
    assert from_dict(Issue, to_dict(i)) == i


def test_repo_aggregates_prs_and_issues():
    repo = Repo(name="canonical/microceph", prs=[], issues=[])
    assert repo.name == "canonical/microceph"
    d = to_dict(repo)
    assert d["prs"] == []
    assert d["issues"] == []
