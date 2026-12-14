"""Real Git histories for author dates, scope and comparison boundaries."""

import os
import subprocess
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from codeyear import runner, scanner


@pytest.fixture(autouse=True)
def git_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "empty.gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Jane")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "jane@example.com")


def git(repo, *args, **env):
    return subprocess.run(
        ["git", "-C", str(repo), *args], env={**os.environ, **env},
        check=True, capture_output=True, text=True, encoding="utf-8",
    ).stdout.strip()


def init(path):
    path.mkdir(parents=True)
    git(path, "init", "-q")
    return path


def commit(repo, message, date="2026-05-02T12:00:00+0800", committed=None, **env):
    (repo / "app.py").write_text(message + "\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message, GIT_AUTHOR_DATE=date,
        GIT_COMMITTER_DATE=committed or date, **env)


def scan(root, year=2026, **kwargs):
    stats, warnings = runner.scan(runner.discover([root]), [root], year, None, **kwargs)
    assert not warnings
    return stats


def test_relative_roots_and_exclusion(tmp_path, monkeypatch):
    parent = tmp_path.resolve()
    for name in ("a", "b"):
        commit(init(parent / name / "demo"), name)
    monkeypatch.chdir(parent)
    stats = scan(Path("."))
    assert stats.repo_count == stats.file_count == 2
    assert dict(stats.repo_commits) == {"a/demo": 1, "b/demo": 1}
    assert runner.discover([Path(".")], exclude=["a/demo"]) == [(parent / "b/demo", parent)]
    roots = [Path("a"), Path("b")]
    combined, warnings = runner.scan(runner.discover(roots), roots, 2026, None)
    assert not warnings
    assert dict(combined.repo_commits) == dict(stats.repo_commits)


def test_author_local_year_is_consistent_after_rebase(tmp_path):
    repo = init(tmp_path / "rebased")
    commit(repo, "first", "2025-12-31T23:59:59-0800", "2026-02-03T12:00:00+0800")
    commit(repo, "second", "2026-01-01T00:00:00+0800", "2025-12-29T12:00:00+0800")
    previous = scan(repo, 2025)
    current = scan(repo, compare=True)
    assert previous.commit_count == current.previous["previous_commits"] == 1
    assert previous.daily == {"2025-12-31": 1}
    assert current.daily == {"2026-01-01": 1}
    assert previous.insertions == current.insertions == current.deletions == 1


def test_lifetime_matches_email_alias_and_mailmap(tmp_path):
    repo = init(tmp_path / "authors")
    commit(repo, "old", "2024-02-02T12:00:00", GIT_AUTHOR_NAME="Jane Old")
    commit(repo, "alias", "2025-03-02T12:00:00",
           GIT_AUTHOR_NAME="Alias", GIT_AUTHOR_EMAIL="alias@example.com")
    commit(repo, "mapped", GIT_AUTHOR_NAME="Prior", GIT_AUTHOR_EMAIL="before@example.com")
    commit(repo, "new", GIT_AUTHOR_NAME="Jane New")
    (repo / ".mailmap").write_text(
        "Jane <jane@example.com> Prior <before@example.com>\n", encoding="utf-8"
    )
    kwargs = {"identity": ("jane@example.com", ""), "aliases": ["ALIAS@example.com"]}
    mapped = scanner.scan_repo(repo, tmp_path, 2026, **kwargs)
    raw = scanner.scan_repo(repo, tmp_path, 2026, use_mailmap=False, **kwargs)
    assert mapped.total_commits == 4
    assert raw.total_commits == 3
    assert sum(c.added for c in mapped.commits) == 2


def test_local_branches_and_tags_exclude_stash_and_remote(tmp_path):
    repo = init(tmp_path / "branches")
    assert scan(repo, all_branches=True).commit_count == 0
    commit(repo, "base")
    original = git(repo, "branch", "--show-current")
    git(repo, "checkout", "-qb", "feature")
    commit(repo, "feature")
    git(repo, "checkout", "--detach", "-q")
    commit(repo, "tag")
    git(repo, "tag", "v1")
    commit(repo, "remote")
    git(repo, "update-ref", "refs/remotes/origin/other", "HEAD")
    git(repo, "checkout", "-q", original)
    (repo / "app.py").write_text("scratch\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "stash", "push", "-q", GIT_AUTHOR_DATE="2026-05-04T12:00:00",
        GIT_COMMITTER_DATE="2026-05-04T12:00:00")
    stats = scan(repo, all_branches=True)
    assert stats.commit_count == stats.total_commits == 3
    assert stats.insertions == 3


def test_detached_head_and_local_git_settings(tmp_path):
    repo = init(tmp_path / "detached")
    commit(repo, "base")
    git(repo, "checkout", "--detach", "-q")
    commit(repo, "detached")
    git(repo, "config", "log.showRoot", "false")
    git(repo, "config", "format.pretty", "oneline")
    git(repo, "config", "color.ui", "always")
    stats = scan(repo, all_branches=True)
    assert stats.commit_count == stats.total_commits == stats.insertions == 2
    assert stats.deletions == 1


def test_batches_keep_oldest_authored_commit(tmp_path, monkeypatch):
    monkeypatch.setattr(scanner, "MAX_COMMITS_PER_REPO", 2)
    repo = init(tmp_path / "batch")
    commit(repo, "mine")
    for i in range(3):
        commit(repo, f"other {i}", GIT_AUTHOR_NAME="Other", GIT_AUTHOR_EMAIL="other@example.com")
    everyone = scan(repo)
    assert everyone.commit_count == everyone.insertions == 4
    assert everyone.deletions == 3
    mine, warnings = runner.scan(
        runner.discover([repo]), [repo], 2026, ("jane@example.com", "Jane")
    )
    assert not warnings
    assert mine.filtered_commits == 3
    assert mine.commit_count == mine.total_commits == mine.insertions == 1


def test_rolling_comparison_separates_tag_windows(tmp_path):
    repo = init(tmp_path / "rolling")
    now = datetime.now()
    for age in (420, 8):
        commit(repo, str(age), (now - timedelta(days=age)).strftime("%Y-%m-%dT12:00:00"))
        git(repo, "tag", f"v{age}")
    basic = scan(repo, now.year, rolling=True)
    compare = scan(repo, now.year, rolling=True, compare=True)
    assert basic.tags_in_year == compare.tags_in_year == 1


def test_cancel_stops_diff_batches(tmp_path, monkeypatch):
    repo = init(tmp_path / "cancel")
    commit(repo, "first")
    commit(repo, "second")
    cancel = threading.Event()
    batches = []
    run = subprocess.run

    def cancel_after_diff(command, **kwargs):
        proc = run(command, **kwargs)
        if "diff-tree" in command:
            batches.append(kwargs["input"])
            cancel.set()
        return proc

    monkeypatch.setattr(scanner, "MAX_COMMITS_PER_REPO", 1)
    monkeypatch.setattr(subprocess, "run", cancel_after_diff)
    with pytest.raises(RuntimeError):
        runner.scan(runner.discover([repo]), [repo], 2026, None, jobs=1, cancel_event=cancel)
    assert len(batches) == 1
