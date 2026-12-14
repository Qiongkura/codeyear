"""Offline regressions for contributed repositories and lifetime counts."""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from codeyear import github_public as github

OWN = {"repository": {"full_name": "jane/a"}}
EXTERNAL = {"repository": {"full_name": "team/b"}}
TOTALS = [{"author": {"login": "jane"}, "weeks": [{"c": 90}]}]


class OfflineAPI:
    token = True
    remaining = None

    def __init__(self):
        self.owned = [OWN["repository"]]
        self.search = Mock(return_value={"total_count": 1, "items": [EXTERNAL]})
        self.totals = Mock(return_value=TOTALS)

    def get(self, path, params=None):
        if path == "/users/jane":
            return {"login": "jane"}
        if path == "/users/jane/repos":
            return self.owned
        if path == "/search/commits":
            return self.search(params)
        if path.endswith("/commits"):
            return [{"sha": path.split("/")[2]}]
        if path.endswith("/stats/contributors"):
            return self.totals(path)
        if "/commits/" in path:
            return {
                "commit": {"author": {"date": "2026-04-02T00:00:00Z"}, "message": "demo"},
                "parents": [{}], "files": [{"filename": "demo.py", "additions": 1}],
                "stats": {"additions": 1},
            }
        raise AssertionError(path)


@pytest.fixture
def api(monkeypatch):
    offline = OfflineAPI()
    monkeypatch.setattr(github, "GitHubAPI", lambda token=None: offline)
    monkeypatch.setattr(github, "time", SimpleNamespace(sleep=Mock()))
    return offline


def test_search_reaches_first_external_repo_on_page_four(api):
    api.search.side_effect = [
        *[{"total_count": 301, "items": [OWN] * 100} for _ in range(3)],
        {"total_count": 301, "items": [EXTERNAL]},
    ]
    stats, warnings, _ = github.fetch_stats(
        "jane", 2026, include_contributed=True, quiet=True, tz="UTC",
    )
    assert [call.args[0]["page"] for call in api.search.call_args_list] == [1, 2, 3, 4]
    assert (stats.repo_count, stats.commit_count, stats.total_commits) == (2, 2, 180)
    assert not warnings and not stats.total_commits_incomplete


@pytest.mark.parametrize(("zone", "window"), [
    ("UTC", "2026-01-01..2026-12-31"),
    ("UTC+8", "2025-12-31..2026-12-31"),
    ("UTC-5", "2026-01-01..2027-01-01"),
])
def test_contributed_search_includes_local_year_boundaries(api, zone, window):
    github.fetch_stats("jane", 2026, include_contributed=True, quiet=True, tz=zone)
    assert f"author-date:{window}" in api.search.call_args.args[0]["q"]


@pytest.mark.parametrize(("total", "incomplete"), [(1000, False), (1001, True)])
def test_exact_search_limit_vs_truncation(api, total, incomplete):
    api.search.return_value = {"total_count": total, "items": [EXTERNAL] * 100}
    stats, warnings, _ = github.fetch_stats("jane", 2026, include_contributed=True, quiet=True)
    assert api.search.call_count == 10
    assert stats.repo_count == 2
    assert bool(warnings) is incomplete


@pytest.mark.parametrize("partial_page", [
    {"items": [], "incomplete_results": True},
    {"items": [EXTERNAL], "total_count": 2},
    {"items": [{}]},
    None,
    RuntimeError("rate limit"),
    OSError("network offline"),
])
def test_incomplete_search_preserves_known_repos_and_warns(api, partial_page):
    api.search.side_effect = [{"items": [EXTERNAL] * 100}, partial_page]
    stats, warnings, _ = github.fetch_stats("jane", 2026, include_contributed=True, quiet=True)
    assert stats.repo_count == 2
    assert warnings and warnings == stats.warnings
    if isinstance(partial_page, Exception):
        assert str(partial_page) in warnings[0]


def test_failed_search_with_no_owned_commits_does_not_fall_back(api, tmp_path):
    api.owned = []
    api.search.side_effect = RuntimeError("search offline")
    result = github.run(
        "jane", datetime.now().year, tmp_path, include_contributed=True, no_cache=True,
        fallback_previous=True, quiet=True,
    )
    assert result == 1
    api.search.assert_called_once()


def test_contributor_stats_retry_can_recover(api):
    api.totals.side_effect = [None, TOTALS]
    stats, warnings, _ = github.fetch_stats("jane", 2026, quiet=True)
    assert api.totals.call_count == 2
    assert stats.total_commits == 90
    assert not warnings and not stats.total_commits_incomplete


@pytest.mark.parametrize("unavailable", [
    None, [], [{"author": {"login": "jane"}, "total": 0}],
    [{"author": {"login": "jane"}, "weeks": [{"c": 15}, {}]}],
    [{"author": {"login": "other"}, "total": 20}],
    OSError("network offline"),
])
def test_missing_or_stale_repo_total_marks_lower_bound(api, unavailable):
    def totals(path):
        if path.startswith("/repos/jane/"):
            return TOTALS
        if isinstance(unavailable, Exception):
            raise unavailable
        return unavailable

    api.totals.side_effect = totals
    stats, warnings, _ = github.fetch_stats("jane", 2026, include_contributed=True, quiet=True)
    assert stats.commit_count == 2
    assert stats.total_commits == 91
    assert stats.as_dict()["total_commits_incomplete"] is True
    assert len(warnings) == 1 and "team/b" in warnings[0]


@pytest.mark.parametrize("problem", ["search", "totals"])
@pytest.mark.parametrize("push", [False, True])
def test_incomplete_public_data_blocks_strict_and_push_before_render(
    api, tmp_path, monkeypatch, problem, push,
):
    if problem == "search":
        api.search.side_effect = RuntimeError("search offline")
    else:
        api.totals.return_value = None
    render = Mock(side_effect=AssertionError("unexpected render"))
    monkeypatch.setattr(github, "render", render)
    result = github.run(
        "jane", 2026, tmp_path / "out", include_contributed=True, no_cache=True,
        require_complete=not push, push_profile=push, profile_repo=tmp_path if push else None,
        quiet=True,
    )
    assert result == 1
    render.assert_not_called()
